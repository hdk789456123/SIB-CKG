"""Independently recount frozen R5 pairs and verify result/usage file bindings offline."""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import resume_r5_dev as continuation
from scripts.run_r5_formal import DEFAULT_BATCH, read, sha, write


def csv_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def exact_p(a, b):
    n, k = a + b, min(a, b)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n) if n else 1.0


def paired_interval(differences):
    rng, n = random.Random(42), len(differences)
    samples = sorted(sum(differences[rng.randrange(n)] for _ in range(n)) / n
                     for _ in range(10000))
    return sum(differences) / n, samples[250], samples[9749]


def verify(batch):
    from backend.infrastructure.eval.qa_runner import load_benchmark, load_results, summarize

    state, execution = read(batch / 'formal_status.json'), read(batch / 'execution_protocol.json')
    assert state['status'] != 'running', 'wait for the single execution to end'
    protected = continuation.previous.verify_frozen(batch)
    budget = continuation.verify_authorization(batch)
    tasks = {t['key']: t for t in execution['tasks']}
    results, items, raw_items, artifact_count, checkpoint_count = {}, {}, {}, 0, 0
    for group in state['groups']:
        key, task = group['group'], tasks[group['group']]
        directory = batch / 'runs' / key
        manifest = read(directory / 'run_manifest.json')
        for name, digest in manifest['artifacts_sha256'].items():
            assert sha(directory / name) == digest, (key, name)
            artifact_count += 1
        paths = [p for p in directory.glob('*.jsonl') if p.name != 'answer_checkpoints.jsonl']
        assert len(paths) == 1
        results[key] = load_results(paths[0])
        items[key] = load_benchmark(ROOT / task['benchmark'], task['split'])
        raw_items[key] = [json.loads(line) for line in (ROOT / task['benchmark']).read_text().splitlines()]
        summarize(items[key], results[key], qualitative_categories={'mechanism'})
        checkpoints = [json.loads(line) for line in (directory / 'answer_checkpoints.jsonl').read_text().splitlines()]
        assert len(checkpoints) == len(results[key]) == task['items']
        for checkpoint, result in zip(checkpoints, results[key], strict=True):
            assert checkpoint['item_id'] == result.item_id
            assert (checkpoint['answer'], checkpoint['cited_papers'], checkpoint['error'] or '') == (
                result.answer, result.cited_papers, result.error or '')
        checkpoint_count += len(checkpoints)
    assert checkpoint_count == budget['completed_questions']
    main_digest = read(batch / 'pre_dev_report_files_sha256.json')['main_results.csv']
    assert sha(batch / 'main_results.csv') == main_digest, 'main table changed during dev continuation'
    pair_rows = csv_rows(batch / 'paired_statistics.csv')
    expected_p = {}
    for row in pair_rows:
        family, scope = row['family'], row['sensitivity_scope']
        available = {t['name']: key for key, t in tasks.items()
                     if (t['group'] == 'main') == (family == 'main')}
        a_key, b_key = available[row['system_a']], available[row['system_b']]
        if a_key not in results or b_key not in results:
            assert row['status'] == '未运行' and not row['paired_n']
            expected_p[(family, scope, row['system_a'])] = None
            continue
        indices = [i for i, item in enumerate(items[a_key]) if item.category != 'mechanism'
                   and (scope == 'all' or not raw_items[a_key][i]['scientific_ambiguity'])]
        a, b = results[a_key], results[b_key]
        assert [r.item_id for r in a] == [r.item_id for r in b]
        only_a = sum(a[i].correct and not b[i].correct for i in indices)
        only_b = sum(b[i].correct and not a[i].correct for i in indices)
        assert (int(row['paired_n']), int(row['only_a']), int(row['only_b'])) == (len(indices), only_a, only_b)
        p_value = exact_p(only_a, only_b)
        assert math.isclose(float(row['p_value']), p_value, abs_tol=1e-12)
        expected_p[(family, scope, row['system_a'])] = p_value
        interval = paired_interval([int(a[i].correct) - int(b[i].correct) for i in indices])
        assert all(math.isclose(float(row[field]), value, abs_tol=1e-12)
                   for field, value in zip(('accuracy_diff_a_minus_b', 'diff_ci95_low', 'diff_ci95_high'), interval, strict=True))
    for family, size in [('main', 4), ('dev', 8)]:
        for scope in ('all', 'exclude_ambiguity'):
            subset = [r for r in pair_rows if r['family'] == family and r['sensitivity_scope'] == scope]
            assert len(subset) == size
            previous = 0.0
            for rank, row in enumerate(sorted(subset, key=lambda r: expected_p[(family, scope, r['system_a'])]
                                              if expected_p[(family, scope, r['system_a'])] is not None else 1)):
                p_value = expected_p[(family, scope, row['system_a'])]
                previous = max(previous, min(1.0, (p_value if p_value is not None else 1) * (size - rank)))
                assert int(row['holm_family_size']) == size
                if p_value is not None:
                    assert math.isclose(float(row['p_holm']), previous, abs_tol=1e-12)
                else:
                    assert not row['p_holm']
    calls = csv_rows(batch / 'per_call.csv')
    missing = sum(not c['total_tokens'] for c in calls)
    assert len(calls) == budget['model_calls'] and missing == budget['unknown_usage_calls']
    assert all(c['vendor_invoice_CNY'] == 'unknown' for c in calls)
    analyses = [json.loads(line) for line in (batch / 'error_analysis_ai.jsonl').read_text().splitlines()]
    for analysis in analyses:
        row = next(r for r in results[analysis['group']] if r.item_id == analysis['item_id'])
        assert analysis['审核方式'] == 'AI辅助审核' and analysis['登记编号'] == 'AI-R5-008'
        assert analysis['结论'] in {'采纳', '保留原值', '排除'}
        assert analysis['answer'] == row.answer and analysis['scores'] == row.scores
        assert analysis['result_sha256'] == row.result_sha256
        assert sha(ROOT / analysis['result_source']) == analysis['result_file_sha256']
    return {'execution_status': state['status'], 'results': checkpoint_count,
            'run_artifacts_sha_verified': artifact_count, 'protected_files_unchanged': protected,
            'previous_475_unchanged': True, 'main_table_byte_identical': True,
            'model_calls': len(calls), 'unknown_usage_calls': missing, 'vendor_invoice_CNY': None,
            'paired_contrasts_executed': sum(r['status'] == '已运行' for r in pair_rows),
            'exact_McNemar_independently_recounted': True, 'Holm_independently_recounted': True,
            'paired_bootstrap_recounted': True, 'bootstrap_iterations': 10000,
            'ai_review_cases': len(analyses), 'ai_review_groups': dict(Counter(a['group'] for a in analyses)),
            'ai_review_unique_questions': len({a['item_id'] for a in analyses}),
            'frozen_question_changes': 0, 'rubric_changes': 0, 'score_changes': 0,
            'historical_R2_test_reruns': 0, 'test_reruns': 0, 'model_API_calls_during_verification': 0,
            'remaining_executions': budget['remaining_questions'], 'budget': budget}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-dir', type=Path, default=DEFAULT_BATCH)
    args = parser.parse_args()
    report = verify(args.batch_dir.resolve())
    write(args.batch_dir / 'dev_final_verification.json', report)
    print(f"bound_results={report['results']}; run_artifacts_sha_ok={report['run_artifacts_sha_verified']}; previous_475_unchanged=True")
    print(f"paired_contrasts={report['paired_contrasts_executed']}/24; McNemar_Holm_bootstrap_recount=matched; paired_bootstrap_iterations=10000")
    print(f"AI_review_cases={report['ai_review_cases']}; unique_questions={report['ai_review_unique_questions']}; score_changes=0; new_model_calls=0")
    print(f"protected_files_unchanged={report['protected_files_unchanged']}; main_table_byte_identical=True; test_reruns=0; remaining_executions={report['remaining_executions']}")


if __name__ == '__main__':
    main()
