"""Report the fixed-ten diagnostics; retain every real call and unknown bill."""
import argparse
import csv
import hashlib
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.eval.graph_query_binding import BoundGraphRowAttestor  # noqa: E402
from backend.infrastructure.eval.usage_io import reconcile_usage_directory  # noqa: E402

BASE = ROOT / 'outputs/eval/r5/batch2-20261215'
OUT = BASE / 'graph_retest_10'


def read(path):
    return json.loads(path.read_text())


def write_csv(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', type=Path, default=OUT)
    parser.add_argument('--graph-protocol', type=Path, default=BASE / 'protocols/common.json')
    args = parser.parse_args()
    OUT = args.out_dir.resolve()
    run = OUT / 'run'
    manifest = read(run / 'run_manifest.json')
    assert manifest['status'] in {'completed', 'completed_with_operational_errors'}
    assert (OUT / 'benchmark.jsonl').read_bytes() == (BASE / 'cost_pilot_10/benchmark.jsonl').read_bytes()
    items = [json.loads(line) for line in (OUT / 'benchmark.jsonl').read_text().splitlines()]
    results = [json.loads(line) for line in next(run.glob('v2_s4_*.jsonl')).read_text().splitlines()]
    assert [x['item_id'] for x in results] == [x['id'] for x in items] and len(items) == 10
    protocol = read(args.graph_protocol)
    attestor = BoundGraphRowAttestor(Path(protocol['graph_nodes']['path']), Path(protocol['graph_edges']['path']))
    graph_nodes = [json.loads(line) for line in Path(protocol['graph_nodes']['path']).read_text().splitlines()]
    material_aliases = {n['_key']: [n.get('label'), n.get('formula'), n.get('canonical'), *n.get('mentions', [])]
                        for n in graph_nodes if n['_label'] == 'Material'}
    prices = read(OUT / 'prices.json')['models']
    calls, questions = [], []
    for position, (item, result) in enumerate(zip(items, results, strict=True), 1):
        trace = read(run / f'traces/{position:04d}.json')
        group = []
        for path in sorted((run / f'model_usage/q{position:04d}').glob('*.json')):
            call = read(path)
            rate = prices[call['model']]
            if 'busy_input' in rate:
                hour = datetime.fromtimestamp(call['finished_unix'], ZoneInfo('Asia/Shanghai')).hour
                band = 'idle' if hour >= 22 or hour < 8 else 'busy'
                input_rate, output_rate = rate[band + '_input'], rate[band + '_output']
            else:
                input_rate, output_rate = rate['input'], rate['output']
            known = all(call.get(k) is not None for k in ['input_tokens', 'output_tokens', 'total_tokens'])
            cost = (call['input_tokens'] * input_rate + call['output_tokens'] * output_rate) / 1e6 if known else None
            row = {'item_id': item['id'], 'component': call['component'], 'model': call['model'],
                   'status': call['status'], 'input_tokens': call.get('input_tokens'),
                   'output_tokens': call.get('output_tokens'), 'total_tokens': call.get('total_tokens'),
                   'reasoning_tokens': call.get('reasoning_tokens'), 'finish_reason': call.get('finish_reason'),
                   'input_rate_CNY_per_million': input_rate, 'output_rate_CNY_per_million': output_rate,
                   'public_list_estimate_CNY': cost, 'vendor_invoice_CNY': None,
                   'source_usage_file': str(path.relative_to(ROOT))}
            group.append(row)
            calls.append(row)
        graph_calls = trace.get('graph_query_rows', [])
        ids = sorted({identity for c in graph_calls if c['status'] == 'verified' and c['all_returned_rows_bound']
                      for identity in c.get('measurement_ids', [])})
        bound_rows = [attestor.expected[identity] for identity in ids]
        expected = item.get('expected_record')
        expected_hit = None
        if expected:
            expected_hit = any(
                r['property'] == expected['property']
                and (r['material_mention'] == expected['material'] or r['material'] == expected['material']
                     or expected['material'] in material_aliases.get(r['material_id'], []))
                and r['value'] == expected['value'] and r['unit'] == expected['unit']
                and all(r[k] == v for k, v in expected['conditions'].items()) for r in bound_rows
            )
        questions.append({'item_id': item['id'], 'category': item['category'],
                          'bound_graph_unique_rows': len(ids), 'graph_calls': len(graph_calls),
                          'graph_values': json.dumps([r['value'] for r in bound_rows]),
                          'graph_measurement_ids': json.dumps(ids), 'expected_record_in_bound_rows': expected_hit,
                          'correct': result['correct'], 'execution_status': trace['status'],
                          'degradations': json.dumps(trace.get('degradations', [])),
                          'model_calls': len(group),
                          'public_list_estimate_CNY': sum(c['public_list_estimate_CNY'] for c in group)
                          if group and all(c['public_list_estimate_CNY'] is not None for c in group) else None,
                          'vendor_invoice_CNY': None})
    usage = reconcile_usage_directory(run / 'model_usage')
    quantitative = [r for r in results if r['category'] != 'mechanism']
    numeric = [r for r in results if r['category'] == 'numeric']
    total_cost = sum(c['public_list_estimate_CNY'] for c in calls) if all(c['public_list_estimate_CNY'] is not None for c in calls) else None
    rewriters = [c for c in calls if c['component'] == 'query_rewrite']
    judges = [c for c in calls if c['component'] == 'independent_judge']
    summary = {'schema': 'r5_graph_retest_v1', 'questions': 10, 'usage': usage,
               'bound_graph_rows_by_item': {q['item_id']: q['bound_graph_unique_rows'] for q in questions},
               'four_required_items_with_rows': sum(q['bound_graph_unique_rows'] > 0 for q in questions[:4]),
               'A007_expected_record_hit': questions[0]['expected_record_in_bound_rows'],
               'A013_expected_record_hit': questions[1]['expected_record_in_bound_rows'],
               'graph_acceptance': all(q['expected_record_in_bound_rows'] for q in questions[:2])
               and sum(q['bound_graph_unique_rows'] > 0 for q in questions[:4]) >= 3,
               'quantitative_n': len(quantitative), 'quantitative_correct': sum(r['correct'] for r in quantitative),
               'quantitative_accuracy': sum(r['correct'] for r in quantitative) / len(quantitative),
               'numeric_record_n': len(numeric), 'numeric_record_correct': sum(r['correct'] for r in numeric),
               'known_public_list_cost_CNY': total_cost,
               'per_question_public_list_estimate_CNY': total_cost / 10 if total_cost is not None else None,
               'vendor_invoice_CNY': None, 'historical_vendor_total_CNY': None,
               'judge_calls': len(judges),
               'judge_mean_output_tokens': statistics.mean(c['output_tokens'] for c in judges)
               if judges and all(c['output_tokens'] is not None for c in judges) else None,
               'mean_total_tokens_per_question': usage.get('total_tokens', 0) / 10,
               'rewrite_calls': len(rewriters),
               'rewrite_mean_output_tokens': statistics.mean(c['output_tokens'] for c in rewriters) if rewriters and all(c['output_tokens'] is not None for c in rewriters) else None,
               'rewrite_length_finishes': sum(c['finish_reason'] == 'length' for c in rewriters),
               'degraded_questions': sum(bool(json.loads(q['degradations'])) for q in questions),
               'full_run_authorized': False, 'question_changes': 0, 'rubric_changes': 0,
               'graph_snapshot_sha256': attestor.snapshot_sha256, 'gold_imported': 0}
    write_csv(OUT / 'per_call.csv', calls)
    write_csv(OUT / 'per_question.csv', questions)
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    original = read(OUT / 'protected_snapshot.json')
    assert original['env_sha256'] == hashlib.sha256((ROOT / '.env').read_bytes()).hexdigest()
    actual = {str(p.relative_to(ROOT)): [p.stat().st_size, p.stat().st_mtime_ns]
              for p in (ROOT / 'outputs/audit').rglob('*') if p.is_file()}
    assert original['audit_files'] == actual
    assert original['audit_dirs'] == sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'outputs/audit').iterdir() if p.is_dir())
    assert all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h for p, h in original['previous_eval'].items())
    print('graph_unique_bound_rows=' + ', '.join(f"{q['item_id']}:{q['bound_graph_unique_rows']}" for q in questions))
    print(f"quantitative_accuracy={summary['quantitative_correct']}/{summary['quantitative_n']}={summary['quantitative_accuracy']:.4f}; numeric_record_accuracy={summary['numeric_record_correct']}/{summary['numeric_record_n']}")
    print(f"judge_mean_output_tokens={summary['judge_mean_output_tokens']}; judge_calls={len(judges)}")
    print(f"per_question_public_list_estimate_CNY={summary['per_question_public_list_estimate_CNY']}; total_public_list_estimate_CNY={total_cost}; vendor_invoice=unknown")
    print(f"graph_acceptance={summary['graph_acceptance']}; full_run_authorized=false; unknown_usage={usage['unknown_usage_n']}; degraded_questions={summary['degraded_questions']}")
    print(f"audit_directories={len(original['audit_dirs'])}; audit_files_unchanged={len(actual)}; previous_eval_files_unchanged={len(original['previous_eval'])}; env_unchanged=1")


if __name__ == '__main__':
    main()
