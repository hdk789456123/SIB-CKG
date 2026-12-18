"""Replay frozen R5 scores and report both sensitivity scopes without model calls."""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.eval.qa_runner import (  # noqa: E402
    load_benchmark,
    load_results,
    summarize,
)
from backend.infrastructure.eval.stats import mcnemar_exact, paired_bootstrap_diff  # noqa: E402
from scripts.run_r5_formal import (  # noqa: E402
    budget_snapshot,
    estimate_call,
    read,
    sha,
    verify_protected,
    write,
)


def csv_file(path, rows, columns=None):
    if columns is None:
        columns = list(dict.fromkeys(key for row in rows for key in row))
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def holm(values):
    """Holm correction retains the full prespecified family, including missing contrasts."""
    count, previous = len(values), 0.0
    adjusted = [None] * count
    for rank, (index, value) in enumerate(sorted(enumerate(values), key=lambda x: 1 if x[1] is None else x[1])):
        candidate = 1.0 if value is None else value
        previous = max(previous, min(1.0, candidate * (count - rank)))
        if value is not None:
            adjusted[index] = previous
    return adjusted


def scoped_items(items, scope):
    return [item for item in items if scope == 'all' or not item['scientific_ambiguity']]


def quality(task, scope, items, results):
    selected = scoped_items(items, scope)
    eligible = [item for item in selected if item['category'] != 'mechanism']
    base = {'system': task['name'], 'group': task['key'], 'split': task['split'],
            'sensitivity_scope': scope, 'planned_items': len(selected),
            'planned_quantitative_n': len(eligible),
            'mechanism_reporting': 'qualitative_only', 'mechanism_in_quality_denominator': False}
    if results is None:
        return {**base, 'status': '未运行', 'executed_n': 0, 'quantitative_n': None,
                'correct': None, 'accuracy': None, 'errors': None, 'unscored': None}
    by_id = {row.item_id: row for row in results}
    rows = [by_id[item['id']] for item in eligible]
    correct = sum(row.correct for row in rows)
    return {**base, 'status': '已运行', 'executed_n': len(selected),
            'quantitative_n': len(rows), 'correct': correct, 'accuracy': correct / len(rows),
            'errors': sum(bool(row.error) for row in rows),
            'errors_scope': 'quantitative_only',
            'executed_errors': sum(bool(by_id[item['id']].error) for item in selected),
            'unscored': sum(not row.scores.get('scored', True) for row in rows),
            'failed_items_retained': True, 'scorer': 'qa_numeric_record_v1',
            'quality_certified': False, 'human_judge_calibrated': False}


def paired(name_a, name_b, scope, family, task_by_name, loaded, items_by_group):
    left_task, right_task = task_by_name[name_a], task_by_name[name_b]
    left, right = loaded.get(left_task['key']), loaded.get(right_task['key'])
    base = {'family': family, 'system_a': name_a, 'system_b': name_b, 'sensitivity_scope': scope}
    if left is None or right is None:
        return {**base, 'status': '未运行', 'paired_n': None, 'only_a': None, 'only_b': None,
                'discordant': None, 'p_value': None, 'p_holm': None, 'accuracy_diff_a_minus_b': None,
                'diff_ci95_low': None, 'diff_ci95_high': None}
    assert [r.item_id for r in left] == [r.item_id for r in right]
    for a, b in zip(left, right, strict=True):
        assert (a.item_content_sha256, a.system_prompt_sha256, a.benchmark_contract_sha256) == (
            b.item_content_sha256, b.system_prompt_sha256, b.benchmark_contract_sha256)
    selected = {item['id'] for item in scoped_items(items_by_group[left_task['key']], scope)
                if item['category'] != 'mechanism'}
    a = [r.correct for r in left if r.item_id in selected]
    b = [r.correct for r in right if r.item_id in selected]
    difference, low, high = paired_bootstrap_diff(a, b, iterations=10000, seed=42)
    return {**base, 'status': '已运行', 'paired_n': len(a), **mcnemar_exact(a, b),
            'accuracy_diff_a_minus_b': difference, 'diff_ci95_low': low, 'diff_ci95_high': high,
            'test': 'two-sided exact McNemar', 'bootstrap': 'paired question, 10000, seed42',
            'mechanism_excluded': True, 'failed_pairs_discarded': 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    batch = args.batch_dir.resolve()
    state, execution = read(batch / 'formal_status.json'), read(batch / 'execution_protocol.json')
    if state['status'] == 'running':
        raise ValueError('formal run must be terminal before generating final tables')
    protected_count = verify_protected(batch)
    initial = read(batch / 'execution_inputs.json')
    assert sha(batch / 'execution_protocol.json') == initial['execution_protocol_sha256']
    assert sha(ROOT / 'scripts/run_r5_formal.py') == initial['runner_sha256']
    assert sha(batch / 'prices.json') == execution['prices_sha256']
    assert all(sha(ROOT / path) == digest for path, digest in execution['protocol_files_sha256'].items())
    audit_now = {str(p.relative_to(ROOT)): [p.stat().st_size, p.stat().st_mtime_ns]
                 for p in (ROOT / 'outputs/audit').rglob('*') if p.is_file()}
    audit_dirs = sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'outputs/audit').rglob('*') if p.is_dir())
    assert audit_now == initial['audit_files'], 'audit files were changed'
    assert audit_dirs == initial['audit_dirs'], 'audit directories were changed'
    assert all(sha(ROOT / path) == digest for path, digest in initial['implementation_sha256'].items()), 'backend code changed during formal execution'
    prices = read(batch / 'prices.json')['models']
    loaded, raw_items, call_tables = {}, {}, {}
    manifests, cost_rows, per_call_rows = {}, [], []
    error_inventory, mechanism_cases = [], []
    for task in execution['tasks']:
        key = task['key']
        directory = batch / 'runs' / key
        raw_items[key] = [json.loads(line) for line in (ROOT / task['benchmark']).read_text().splitlines()]
        path = directory / 'run_manifest.json'
        manifest = read(path) if path.is_file() else None
        manifests[key] = manifest
        result_files = list(directory.glob('*.jsonl'))
        result_files = [p for p in result_files if p.name != 'answer_checkpoints.jsonl']
        if manifest and manifest['status'] in {'completed', 'completed_with_operational_errors'}:
            assert len(result_files) == 1, key
            results = load_results(result_files[0])
            items = load_benchmark(ROOT / task['benchmark'], task['split'])
            summarize(items, results, qualitative_categories={'mechanism'})
            loaded[key] = results
            assert len(results) == task['items']
            for result, item in zip(results, raw_items[key], strict=True):
                assert result.item_id == item['id']
                if result.category == 'mechanism':
                    mechanism_cases.append({'group': key, 'item_id': item['id'], 'split': task['split'],
                                            'question': item['question'], 'answer': result.answer,
                                            'error': result.error, 'reporting': 'qualitative_only',
                                            'rate_reported': False})
                elif not result.correct:
                    error_inventory.append({
                        'group': key, 'system': task['name'], 'split': task['split'],
                        'item_id': item['id'], 'category': item['category'], 'question': item['question'],
                        'scientific_ambiguity': item['scientific_ambiguity'],
                        'expected_value': item.get('expected_value'), 'expected_unit': item.get('expected_unit'),
                        'expected_record': item.get('expected_record'), 'expected_ranking': item.get('expected_ranking'),
                        'expected_papers': item.get('expected_papers'), 'rubric': item['rubric'],
                        'source_record_ids': item['source_record_ids'], 'answer': result.answer,
                        'error': result.error, 'scores': result.scores, 'refused': result.refused,
                        'trace_path': str((directory / f'traces/{result.item_position:04d}.json').relative_to(ROOT)),
                        'result_source': str(result_files[0].relative_to(ROOT)),
                    })
        group_calls = []
        for position, item in enumerate(raw_items[key], 1):
            for usage_path in sorted((directory / f'model_usage/q{position:04d}').glob('*.json')):
                call = read(usage_path)
                estimate = estimate_call(call, prices)
                row = {
                    'group': key, 'system': task['name'], 'split': task['split'], 'item_id': item['id'],
                    'scientific_ambiguity': item['scientific_ambiguity'],
                    'component': call['component'], 'model': call['model'], 'status': call['status'],
                    'input_tokens': call.get('input_tokens'), 'output_tokens': call.get('output_tokens'),
                    'total_tokens': call.get('total_tokens'), 'finish_reason': call.get('finish_reason'),
                    'error_type': call.get('error_type'),
                    'error_chain_types': json.dumps(call.get('error_chain_types', [])),
                    'started_unix': call.get('started_unix'), 'finished_unix': call.get('finished_unix'),
                    'public_rate_estimate_CNY': estimate['known_CNY'],
                    'input_rate_CNY_per_million': estimate.get('input_rate'),
                    'output_rate_CNY_per_million': estimate.get('output_rate'),
                    'rate_mode': estimate.get('rate_mode'), 'vendor_invoice_CNY': 'unknown',
                    'source_file': str(usage_path.relative_to(ROOT)),
                }
                group_calls.append(row)
                per_call_rows.append(row)
        call_tables[key] = group_calls
        for scope in ('all', 'exclude_ambiguity'):
            selected = scoped_items(raw_items[key], scope)
            ids = {i['id'] for i in selected}
            calls = [c for c in group_calls if c['item_id'] in ids]
            group_results = loaded.get(key)
            selected_results = [r for r in group_results if r.item_id in ids] if group_results else []
            known_calls = [c for c in calls if c['public_rate_estimate_CNY'] is not None]
            unknown = len(calls) - len(known_calls)
            latency = [r.latency_s for r in selected_results]
            cost_rows.append({
                'group': key, 'system': task['name'], 'split': task['split'], 'sensitivity_scope': scope,
                'status': '已运行' if group_results else ('部分运行' if calls else '未运行'),
                'planned_n': len(selected), 'executed_n': len(selected_results),
                'model_calls': len(calls) if manifest else None, 'unknown_usage_calls': unknown if manifest else None,
                'known_input_tokens': sum(c['input_tokens'] or 0 for c in known_calls) if manifest else None,
                'known_output_tokens': sum(c['output_tokens'] or 0 for c in known_calls) if manifest else None,
                'total_tokens': sum(c['total_tokens'] for c in calls) if calls and all(c['total_tokens'] is not None for c in calls) else None,
                'known_public_rate_subtotal_CNY': sum(c['public_rate_estimate_CNY'] for c in known_calls) if manifest else None,
                'public_rate_cost_CNY': sum(c['public_rate_estimate_CNY'] for c in known_calls) if calls and not unknown else None,
                'public_rate_cost_per_execution_CNY': sum(c['public_rate_estimate_CNY'] for c in known_calls) / len(selected_results) if selected_results and calls and not unknown else None,
                'vendor_invoice_CNY': 'unknown', 'historical_vendor_total_CNY': 'unknown',
                'latency_p50_s': statistics.median(latency) if latency else None,
                'latency_p95_s': sorted(latency)[max(0, math.ceil(.95 * len(latency)) - 1)] if latency else None,
                'executed_errors': sum(bool(r.error) for r in selected_results) if group_results else None,
                'mechanism_included_in_cost_latency': True,
            })
    pairs = []
    main_tasks = {t['name']: t for t in execution['tasks'] if t['group'] == 'main'}
    dev_tasks = {t['name']: t for t in execution['tasks'] if t['group'] != 'main'}
    for family, names, tasks in [('main', execution['statistics']['main_prespecified_pairs'], main_tasks),
                                 ('dev', execution['statistics']['dev_prespecified_pairs'], dev_tasks)]:
        for scope in ('all', 'exclude_ambiguity'):
            rows = [paired(a, b, scope, family, tasks, loaded, raw_items) for a, b in names]
            for row, corrected in zip(rows, holm([r['p_value'] for r in rows]), strict=True):
                row['p_holm'] = corrected
                row['holm_family_size'] = len(names)
            pairs.extend(rows)
    main_rows, ablation_rows = [], []
    for task in execution['tasks']:
        for scope in ('all', 'exclude_ambiguity'):
            row = quality(task, scope, raw_items[task['key']], loaded.get(task['key']))
            if task['group'] == 'main':
                row['comparison_reference'] = 's4'
                paired_row = next((p for p in pairs if p['family'] == 'main' and p['system_a'] == task['name'] and p['sensitivity_scope'] == scope), None)
                main_rows.append({**row, **({k: v for k, v in paired_row.items() if k not in {'status', 'system_a', 'system_b', 'family', 'sensitivity_scope'}} if paired_row else {})})
            elif task['group'] != 'paired_reference':
                paired_row = next(p for p in pairs if p['family'] == 'dev' and p['system_a'] == task['name'] and p['sensitivity_scope'] == scope)
                reference = quality(dev_tasks['s4'], scope, raw_items[dev_tasks['s4']['key']], loaded.get(dev_tasks['s4']['key']))
                ablation_rows.append({**row, 'reference_s4_correct': reference['correct'],
                                      'reference_s4_n': reference['quantitative_n'],
                                      'interpretation_limit': 'OQ-R5-005: frozen graph versions differ' if task['name'] == 'no_entity_linking' else '',
                                      **{k: v for k, v in paired_row.items() if k not in {'status', 'system_a', 'system_b', 'family', 'sensitivity_scope'}}})
    csv_file(batch / 'main_results.csv', main_rows)
    csv_file(batch / 'ablation_results.csv', ablation_rows)
    csv_file(batch / 'cost_latency.csv', cost_rows)
    csv_file(batch / 'paired_statistics.csv', pairs)
    csv_file(batch / 'per_call.csv', per_call_rows, columns=list(per_call_rows[0]) if per_call_rows else ['group','item_id','model','total_tokens'])
    write(batch / 'error_inventory.json', error_inventory)
    write(batch / 'mechanism_cases.json', mechanism_cases)
    if (batch / 'dev_authorization_300_20261217.json').is_file():
        from scripts.resume_r5_dev import verify_authorization

        budget = verify_authorization(batch)
    elif (batch / 'resume_authorization_20261217.json').is_file():
        from scripts.resume_r5_formal import verify_authorization

        budget = verify_authorization(batch)
    else:
        budget = budget_snapshot(batch)
    summary = {
        'schema': 'r5_formal_report_20261216', 'execution_status': state['status'],
        'planned_question_executions': 646, 'completed_groups': len(loaded),
        'completed_question_executions': sum(len(r) for r in loaded.values()),
        'unexecuted_groups': [t['key'] for t in execution['tasks'] if t['key'] not in loaded],
        'main_table_rows': len(main_rows), 'ablation_table_rows': len(ablation_rows),
        'cost_latency_rows': len(cost_rows), 'paired_comparisons_planned': 24,
        'paired_comparisons_executed': sum(p['status'] == '已运行' for p in pairs),
        'error_inventory_rows': len(error_inventory), 'mechanism_case_rows': len(mechanism_cases),
        'mechanism_rates_reported': 0, 'frozen_question_changes': 0, 'rubric_changes': 0,
        'protected_files_unchanged': protected_count, 'audit_files_unchanged': len(audit_now),
        'audit_directories_unchanged': len(audit_dirs),
        'budget': budget, 'ai_review_entry': 'AI-R5-008',
        'quality_certified': False, 'human_review_completed': False, 'vendor_invoice_CNY': None,
        'no_entity_linking_interpretation': 'OQ-R5-005: frozen graph-version contrast, not pure causal entity-linking effect',
    }
    write(batch / 'summary.json', summary)
    print(f"formal_groups={len(loaded)}/14; question_executions={summary['completed_question_executions']}/646; status={state['status']}")
    print('sensitivity_scopes=test95/78 (quality92/75); dev19/18 (quality18/17); mechanism_rates=0')
    print(f"tables=main_results.csv,ablation_results.csv,cost_latency.csv; paired_contrasts={summary['paired_comparisons_executed']}/24; Holm_families=4,8")
    print(f"model_calls={budget['model_calls']}; unknown_usage_calls={budget['unknown_usage_calls']}; public_rate_cost_CNY={budget['public_rate_cost_CNY']}; vendor_invoice=unknown")
    print(f"error_inventory={len(error_inventory)}; protected_files_unchanged={protected_count}; audit_files_unchanged={len(audit_now)}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
