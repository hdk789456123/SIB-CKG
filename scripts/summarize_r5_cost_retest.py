"""Reconcile the same-ten retest, preserving unknown usage and real failure states."""
import argparse
import csv
import io
import json
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.eval.usage_io import reconcile_usage_directory  # noqa: E402

BASE = ROOT / 'outputs/eval/r5/batch2-20261215'
OUT = BASE / 'cost_retest_10_schema'


def write_csv(path, rows):
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator=chr(10))
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(out.getvalue(), encoding='utf-8-sig')


def mean_or_unknown(values):
    return statistics.mean(values) if values and all(v is not None for v in values) else None


def main():
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=OUT)
    OUT = parser.parse_args().run_dir.resolve()
    run = OUT / 'run'
    manifest = json.loads((run / 'run_manifest.json').read_text())
    assert manifest['status'] in {'completed', 'completed_with_operational_errors'}
    original = BASE / 'cost_pilot_10/benchmark.jsonl'
    assert original.read_bytes() == (OUT / 'benchmark.jsonl').read_bytes()
    items = [json.loads(line) for line in (OUT / 'benchmark.jsonl').read_text().splitlines()]
    assert len(items) == 10 and all(r['split'] == 'dev' for r in items)
    prices = json.loads((OUT / 'prices.json').read_text())['models']
    calls, questions = [], []
    for position, item in enumerate(items, 1):
        trace = json.loads((run / f'traces/{position:04d}.json').read_text())
        group = []
        for path in sorted((run / f'model_usage/q{position:04d}').glob('*.json')):
            c = json.loads(path.read_text())
            rate = prices[c['model']]
            if 'busy_input' in rate:
                hour = datetime.fromtimestamp(c['finished_unix'], ZoneInfo('Asia/Shanghai')).hour
                band = 'idle' if hour >= 22 or hour < 8 else 'busy'
                ir, or_ = rate[band + '_input'], rate[band + '_output']
            else:
                ir, or_ = rate['input'], rate['output']
            known = all(c.get(k) is not None for k in ['input_tokens', 'output_tokens', 'total_tokens'])
            if known:
                assert c['input_tokens'] + c['output_tokens'] == c['total_tokens']
            cost = (c['input_tokens'] * ir + c['output_tokens'] * or_) / 1e6 if known else None
            row = {'item_id': item['id'], 'category': item['category'], 'component': c['component'],
                   'model': c['model'], 'status': c['status'], 'error_type': c.get('error_type'),
                   'error_chain_types': json.dumps(c.get('error_chain_types', [])),
                   'input_tokens': c.get('input_tokens'), 'output_tokens': c.get('output_tokens'),
                   'total_tokens': c.get('total_tokens'), 'output_text_chars': c.get('output_text_chars'),
                   'finish_reason': c.get('finish_reason'), 'reasoning_tokens': c.get('reasoning_tokens'),
                   'input_rate_CNY_per_million': ir, 'output_rate_CNY_per_million': or_,
                   'public_list_estimate_CNY': cost, 'vendor_invoice_CNY': None,
                   'source_usage_file': str(path.relative_to(ROOT))}
            calls.append(row)
            group.append(row)
        fully_known = all(c['total_tokens'] is not None for c in group)
        questions.append({'item_id': item['id'], 'category': item['category'], 'status': trace['status'],
            'model_calls': len(group), 'known_tokens': sum(c['total_tokens'] or 0 for c in group),
            'total_tokens': sum(c['total_tokens'] for c in group) if fully_known else None,
            'known_public_list_subtotal_CNY': sum(c['public_list_estimate_CNY'] or 0 for c in group),
            'public_list_estimate_CNY': sum(c['public_list_estimate_CNY'] for c in group) if fully_known else None,
            'unknown_usage_calls': sum(c['total_tokens'] is None for c in group),
            'latency_seconds': trace['elapsed_seconds'], 'vendor_invoice_CNY': None})
    write_csv(OUT / 'per_call.csv', calls)
    write_csv(OUT / 'per_question.csv', questions)
    judges = [c for c in calls if c['component'] == 'independent_judge']
    planners = [c for c in calls if c['component'] == 'planner']
    text2cypher = [c for c in calls if c['component'] == 'text2cypher']
    raw_judges = []
    for path in sorted((OUT / 'judge_responses').glob('*.json')):
        response = json.loads(path.read_text())
        assert len(response) == 1
        raw_judges.append(json.loads(response[0]))
    reasons = [len(r['reason']) for r in raw_judges if isinstance(r.get('reason'), str)]
    projections = {}
    for split in ['dev', 'test']:
        target = [json.loads(line) for line in (ROOT / f'data/benchmark/v2/{split}.jsonl').read_text().splitlines()]
        counts = Counter(r['category'] for r in target)
        costs = [mean_or_unknown([q['public_list_estimate_CNY'] for q in questions if q['category'] == cat]) for cat in counts]
        projections[split] = sum(cost * n for cost, n in zip(costs, counts.values(), strict=True)) if all(v is not None for v in costs) else None
    projected_total = 5 * projections['test'] + 9 * projections['dev'] if all(v is not None for v in projections.values()) else None
    summary = {
        'schema': 'r5_same_ten_retest_v1', 'questions': 10, 'usage': reconcile_usage_directory(run / 'model_usage'),
        'mean_input_tokens': mean_or_unknown([c['input_tokens'] for c in calls]),
        'per_question_mean_tokens': mean_or_unknown([q['total_tokens'] for q in questions]),
        'per_question_mean_known_tokens_lower_bound': sum(q['known_tokens'] for q in questions) / 10,
        'judge_calls': len(judges), 'judge_mean_output_tokens': mean_or_unknown([c['output_tokens'] for c in judges]),
        'judge_mean_output_text_chars': mean_or_unknown([c['output_text_chars'] for c in judges]),
        'judge_max_output_tokens': max((c['output_tokens'] for c in judges if c['output_tokens'] is not None), default=None),
        'judge_mean_reason_chars': statistics.mean(reasons) if len(reasons) == len(judges) else None,
        'judge_max_reason_chars': max(reasons) if len(reasons) == len(judges) and reasons else None,
        'judge_raw_responses': len(raw_judges),
        'judge_length_finishes': sum(c['finish_reason'] == 'length' for c in judges),
        'planner_calls': len(planners), 'planner_mean_output_tokens': mean_or_unknown([c['output_tokens'] for c in planners]),
        'planner_length_finishes': sum(c['finish_reason'] == 'length' for c in planners),
        'text2cypher_calls': len(text2cypher), 'text2cypher_failures': sum(c['status'] != 'returned' for c in text2cypher),
        'operational_error_questions': sum(q['status'] != 'completed' for q in questions),
        'known_public_list_subtotal_CNY': sum(q['known_public_list_subtotal_CNY'] for q in questions),
        'per_question_mean_public_list_cost_CNY': mean_or_unknown([q['public_list_estimate_CNY'] for q in questions]),
        'vendor_invoice_CNY': None, 'historical_vendor_total_CNY': None,
        'S4_proxy_test95_CNY': projections['test'], 'S4_proxy_dev29_CNY': projections['dev'],
        'planned_736_executions_S4_proxy_CNY': projected_total,
        'planned_736_executions_with_50pct_reserve_CNY': projected_total * 1.5 if projected_total is not None else None,
        'projection_limitation': 'Only S4 is measured, two items/category. 5 test systems and 9 dev systems/reference are S4 proxies; not a measured total, guarantee, or budget approval. Reserve is a planning assumption.',
        'question_changes': 0, 'rubric_changes': 0, 'full_run_authorized': False,
    }
    # All input/output means are per question, including failed calls when usage is known.
    complete = all(c['input_tokens'] is not None and c['output_tokens'] is not None for c in calls)
    summary['mean_input_tokens'] = sum(c['input_tokens'] for c in calls) / 10 if complete else None
    summary['mean_output_tokens'] = sum(c['output_tokens'] for c in calls) / 10 if complete else None
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + chr(10))
    print(f"retest_questions=10; model_calls={len(calls)}; unknown_usage={summary['usage']['unknown_usage_n']}; operational_errors={summary['operational_error_questions']}")
    print(f"mean_input_tokens={summary['mean_input_tokens']}; mean_output_tokens={summary['mean_output_tokens']}; mean_total_tokens={summary['per_question_mean_tokens']}")
    print(f"judge_calls={len(judges)}; judge_mean_output_tokens={summary['judge_mean_output_tokens']}; judge_mean_output_chars={summary['judge_mean_output_text_chars']}; judge_length_finishes={summary['judge_length_finishes']}")
    print(f"judge_mean_reason_chars={summary['judge_mean_reason_chars']}; judge_max_reason_chars={summary['judge_max_reason_chars']}; raw_judge_responses={len(raw_judges)}")
    print(f"planner_calls={len(planners)}; planner_length_finishes={summary['planner_length_finishes']}; text2cypher_calls={len(text2cypher)}; text2cypher_failures={summary['text2cypher_failures']}")
    print(f"known_public_list_cost_CNY={summary['known_public_list_subtotal_CNY']}; mean_question_cost_CNY={summary['per_question_mean_public_list_cost_CNY']}; vendor_invoice=unknown")
    print(f"planned_executions=736; S4_proxy_CNY={projected_total}; with_50pct_reserve_CNY={summary['planned_736_executions_with_50pct_reserve_CNY']}; full_run_authorized=false")


if __name__ == '__main__':
    main()
