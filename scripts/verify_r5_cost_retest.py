"""Read-only acceptance of repaired R5 dev cost telemetry and reporting scope."""
import argparse
import csv
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.eval.usage_io import reconcile_usage_directory  # noqa: E402
from backend.infrastructure.verification.judge import CompactJudgePayload  # noqa: E402

BASE = ROOT / 'outputs/eval/r5/batch2-20261215'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csv_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, default=BASE / 'cost_retest_10_schema')
    parser.add_argument('--protected-snapshot', type=Path)
    parser.add_argument('--previous-eval-sha', type=Path)
    args = parser.parse_args()
    out = args.run_dir.resolve()
    run = out / 'run'
    m = read(run / 'run_manifest.json')
    assert m['status'] == 'completed', m['status']
    assert len(list((run / 'traces').glob('*.json'))) == 10
    assert (out / 'benchmark.jsonl').read_bytes() == (BASE / 'cost_pilot_10/benchmark.jsonl').read_bytes()
    assert all(sha(ROOT / p) == h for p, h in m['implementation_sha256'].items())
    assert all(sha(run / p) == h for p, h in m['artifacts_sha256'].items())
    frozen = read(BASE / 'frozen_input_sha256.json')
    assert all(sha(ROOT / p) == h for p, h in frozen.items())
    print(f'frozen_files_unchanged={len(frozen)}; implementation_files_unchanged={len(m["implementation_sha256"])}; identical_retest_items=10')
    usage = reconcile_usage_directory(run / 'model_usage')
    calls = [read(p) for p in sorted((run / 'model_usage').glob('*/*.json'))]
    traces = [read(p) for p in sorted((run / 'traces').glob('*.json'))]
    assert usage['unknown_usage_n'] == 0 and all(c['status'] == 'returned' for c in calls)
    assert all(t['status'] == 'completed' and not t['degradations'] for t in traces)
    assert [c for t in traces for c in t['model_calls']] == calls
    s = read(out / 'summary.json')
    assert math.isclose(s['per_question_mean_tokens'], usage['total_tokens'] / 10)
    saved = csv_rows(out / 'per_call.csv')
    assert len(saved) == len(calls)
    assert sum(int(c['total_tokens']) for c in saved) == usage['total_tokens']
    assert all(c['vendor_invoice_CNY'] == '' for c in saved)
    assert math.isclose(sum(float(c['public_list_estimate_CNY']) for c in saved), s['known_public_list_subtotal_CNY'])
    assert math.isclose(s['per_question_mean_public_list_cost_CNY'], s['known_public_list_subtotal_CNY'] / 10)
    assert s['vendor_invoice_CNY'] is None and s['historical_vendor_total_CNY'] is None
    print(f'model_calls={len(calls)}; known_usage={usage["known_usage_n"]}; unknown_usage=0; operational_errors=0; mean_tokens={s["per_question_mean_tokens"]}')
    judges = [c for c in calls if c['component'] == 'independent_judge']
    planners = [c for c in calls if c['component'] == 'planner']
    raw = sorted((out / 'judge_responses').glob('*.json'))
    assert len(planners) == 10 and judges and len(judges) == len(raw)
    for path, call in zip(raw, judges, strict=True):
        responses = read(path)
        assert len(responses) == 1 and len(responses[0]) == call['output_text_chars']
        verdict = CompactJudgePayload.model_validate(json.loads(responses[0]))
        assert len(verdict.reason) <= 80 and all(i <= 6 for i in verdict.evidence_ids)
    assert all(c['output_tokens'] <= 1200 and c['finish_reason'] != 'length' for c in judges)
    assert all(c['output_tokens'] <= 1500 and c['finish_reason'] != 'length' for c in planners)
    assert s['judge_length_finishes'] == s['planner_length_finishes'] == s['text2cypher_failures'] == 0
    print(f'judge_schemas_valid={len(judges)}; judge_max_reason_chars={s["judge_max_reason_chars"]}; judge_length_finishes=0; planner_length_finishes=0; text2cypher_failures=0')
    aggregate = read(run / 'summary.json')
    assert aggregate['n'] == 10 and aggregate['quantitative_n'] == 8
    assert aggregate['by_category']['mechanism'] == {'n': 2, 'reporting': 'qualitative_only'}
    design = read(BASE / 'execution_protocol_v2.json')
    assert len(design['main_comparisons']) == 5 and all(r['split'] == 'test' and r['items'] == 95 for r in design['main_comparisons'])
    assert len(design['dev_variants']) == 8 and all(r['split'] == 'dev' and r['items'] == 29 for r in design['dev_variants'])
    assert design['dev_reference']['name'] == 's4' and design['dev_reference']['items'] == 29
    assert design['statistics']['binary_significance'] == 'two-sided exact McNemar'
    assert design['statistics']['independent_proportion_comparison'] is False
    assert design['full_run_authorized'] is False
    print('main_groups=5; test_items=95; dev_variants=8; dev_items=29; planned_executions=736; mechanism_rates=excluded; paired_test=exact_McNemar; full_run_authorized=false')
    if args.protected_snapshot:
        old = read(args.protected_snapshot)
        actual = {str(f.relative_to(ROOT)): [f.stat().st_size, f.stat().st_mtime_ns] for f in (ROOT / 'outputs/audit').rglob('*') if f.is_file()}
        directories = sorted(str(f.relative_to(ROOT)) for f in (ROOT / 'outputs/audit').iterdir() if f.is_dir())
        assert actual == old['audit_files'] and directories == sorted(old['audit_dirs'])
        assert sha(ROOT / '.env') == old['env_sha256']
        print(f'audit_directories={len(directories)}; protected_audit_files_unchanged={len(actual)}; env_unchanged=1')
    else:
        print('audit_and_env_snapshot_comparison=not_run')
    if args.previous_eval_sha:
        old = read(args.previous_eval_sha)
        assert all(sha(ROOT / p) == h for p, h in old.items())
        print(f'historical_eval_files_unchanged={len(old)}')
    nums = csv_rows(ROOT / 'outputs/thesis/numbers.csv')
    assert len(nums) + 1 <= 150 and len({r['metric'] for r in nums}) == len(nums)
    assert next(r['value'] for r in nums if r['metric'] == 'model_vendor_billed_total_cny_20261215') == 'unknown'
    for path in ['docs/HANDOFF_CODEX.md', 'docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md', 'docs/thesis_planning/2026-12-14-plan-status-audit.md']:
        old = subprocess.check_output(['git', 'show', '452d3ef:' + path], cwd=ROOT).decode().splitlines(keepends=True)
        current = (ROOT / path).read_text().splitlines(keepends=True)
        assert old[:1] == current[:1] and old[4:] == current[4:]
    print(f'numbers_main_lines={len(nums)+1}; historical_invoice=unknown; status_documents_only_three_status_lines=3')


if __name__ == '__main__':
    main()
