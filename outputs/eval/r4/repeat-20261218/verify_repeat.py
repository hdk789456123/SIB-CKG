"""AI-R4-004 read-only recomputation, provenance and immutability verification.

Never invokes a live model, database, test benchmark, or R5 runner. Saved response
replay is control-flow validation only and does not add evaluation observations.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.tools.text2cypher import SYSTEM_PROMPT, Text2Cypher  # noqa: E402
from scripts.eval_text2cypher_dev_repeat import (  # noqa: E402
    ANALYSIS_POLICY,
    C1_CODE,
    DEV,
    DEV_SHA,
    DOCS,
    ENTRY,
    FIX2,
    OLD_PROMPT_SHA,
    PREFIXES,
    SCORING_POLICY,
    N,
    budget_summary,
    build_ledger_rows,
    build_repeat_summary,
    csv_rows,
    descriptive,
    file_sha,
    inventory,
    load_fixed_inputs,
    old_verifier_readonly,
    read,
    render_report,
    round_summary,
    score_result,
    sha,
    write,
)


def guard_check():
    guard = read(OUT / 'repeat_guard.json')
    for name, digest in guard['protected_sha256'].items():
        assert file_sha(ROOT / name) == digest, 'protected file changed: ' + name
    for prefix in PREFIXES:
        assert inventory(prefix) == {n: d for n, d in guard['protected_sha256'].items() if n.startswith(prefix + '/')}, prefix
    assert inventory('outputs/audit') == guard['audit_sha256'], 'audit changed'
    assert sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'outputs/audit').rglob('*') if p.is_dir()) == guard['audit_dirs']
    assert sha(DEV) == guard['dev_sha256'] == DEV_SHA
    assert hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() == OLD_PROMPT_SHA
    old = read(FIX2 / 'text2cypher_execution_freeze.json')
    for name, digest in old['code_sha256'].items():
        assert sha(ROOT / name) == digest, name
    return guard


def preflight():
    guard = guard_check()
    assert read(OUT / 'verify_fix2_before_repeat.json') == guard['old_verifier_before_repeat']
    assert guard['old_verifier_before_repeat']['protected_changes'] == 0
    assert descriptive([1, 2, 3, 4, 5]) == {'n': 5, 'mean': 3, 'sample_SD': math.sqrt(2.5), 'min': 1, 'max': 5}
    assert descriptive([1])['sample_SD'] is None
    assert descriptive([])['mean'] is None
    budget = budget_summary([])
    assert math.isclose(budget['global_planning_total_CNY'], 755.57753, abs_tol=1e-9)
    assert math.isclose(budget['combined_R4_planning_CNY'], 5.57753, abs_tol=1e-9)
    unknown = budget_summary([{'status': 'failed', 'cost': {'public_rate_estimate_CNY': None, 'unknown_usage_reserve_CNY': .25}}])
    assert unknown['unknown_usage_calls'] == 1 and unknown['batch_public_rate_total_CNY'] is None
    assert unknown['vendor_invoice_CNY'] is None and unknown['batch_planning_total_CNY'] == .25
    def fake(ok, correct):
        return {'complete': True, 'executed_questions': 29,
                'metrics': {'overall': {'ok': ok, 'correct': correct, 'executable_rate': ok/29, 'result_accuracy': correct/26}}}
    assert build_repeat_summary([fake(v, 5) for v in [7, 10, 12, 15, 18]], [], None)['range_covers_both_001_002_ok'] is True
    assert build_repeat_summary([fake(v, 5) for v in [8, 10, 12, 15, 17]], [], None)['range_covers_both_001_002_ok'] is False
    assert build_repeat_summary([fake(10, 5)], [], 'budget') ['range_covers_both_001_002_ok'] is None
    result = {'protected_files': len(guard['protected_sha256']), 'protected_changes': 0,
              'C1_prompt_sha256': OLD_PROMPT_SHA, 'statistics_boundary_checks': 9,
              'starting_global_planning_CNY': budget['global_planning_total_CNY'],
              'starting_R4_planning_CNY': budget['combined_R4_planning_CNY'], 'API_calls': 0}
    write(OUT / 'preflight.json', result)
    print(f"repeat_preflight: protected_files={result['protected_files']}; protected_changes=0; C1_prompt_identical=true; starting_global_planning_CNY={budget['global_planning_total_CNY']:.5f}; API_calls=0")
    return result


async def replay_case(case):
    responses, reads = list(case['API_calls']), list(case['neo4j_reads'])
    class SavedBackend:
        async def complete(self, messages):
            assert responses, 'unrecorded model call'
            saved = responses.pop(0)
            assert saved['messages'] == messages
            if 'error' in saved:
                exception = type(saved['error_type'], (Exception,), {})
                raise exception(saved['error'])
            return saved['response_text'], {'finish_reason': saved['finish_reason']}
    class SavedReader:
        def read(self, cypher, parameters=None, *, timeout_s=10):
            assert reads, 'unrecorded database read'
            saved = reads.pop(0)
            assert saved['cypher'] == cypher and saved['parameters'] == parameters
            if 'error' in saved:
                matching = next(e for e in case['errors'] if e.endswith(saved['error'][:300]))
                exception = type(matching.split(':', 1)[0], (Exception,), {})
                raise exception(saved['error'])
            assert saved['returned_rows'] == len(case['rows'])
            return case['rows']
    result = await Text2Cypher(SavedBackend(), SavedReader(), max_repairs=1).run(case['question'])
    assert not responses and not reads
    for key in ['status', 'attempts', 'cypher', 'rows', 'errors']:
        assert getattr(result, key) == case[key], (case['round'], case['id'], key)


def check_old_verifier_unchanged_scope(guard):
    """Run unmodified old verify() without writes; classify its literal scope failure."""
    result = {'before_repeat_passed': True, 'old_verifier_modified': False,
              'code_and_immutable_evidence_checks': 'passed_by_repeat_guard',
              'old_ledger_prefix_sha256': guard['prior_detail_sha256']}
    try:
        old_verifier_readonly()
        result.update(after_repeat='passed', failure_line=None)
    except AssertionError as error:
        tb = error.__traceback__
        frames = []
        while tb:
            frames.append({'file': tb.tb_frame.f_code.co_filename, 'line': tb.tb_lineno})
            tb = tb.tb_next
        frame = frames[-1]
        source = Path(frame['file']).read_text().splitlines()[frame['line'] - 1]
        assert frame['file'].endswith('fix2-20261218/verify_fix2.py')
        assert "assert inventory(prefix)" in source and "prefix" in frame['file'] or "assert inventory(prefix)" in source
        result.update(after_repeat='expected_inventory_assertion_failure', failure_line=frame,
                      original_assertion=source.strip(),
                      reason='old verifier requires exact old outputs/eval/r4 path inventory; authorized repeat directory adds paths; old code/inputs unchanged')
    return result


def verify():
    guard = guard_check()
    freeze = read(OUT / 'text2cypher_execution_freeze.json')
    assert freeze['N'] == N == 5 and freeze['dev_sha256'] == DEV_SHA
    assert freeze['prompt_sha256'] == OLD_PROMPT_SHA
    assert freeze['repeat_guard_sha256'] == sha(OUT / 'repeat_guard.json')
    assert freeze['analysis_policy'] == ANALYSIS_POLICY and freeze['scoring_policy'] == SCORING_POLICY
    assert freeze['maximum_API_requests'] == 435 and freeze['maximum_API_requests_per_round'] == 87
    assert freeze['max_logical_attempts'] == 2 and freeze['call_json_max_retries'] == 2
    assert freeze['retry_feedback'] == 'Return one valid JSON object only.' and freeze['SDK_max_retries'] == 0
    assert freeze['model'] == 'qwen4-max' and freeze['temperature'] == 0.0
    assert freeze['disable_thinking'] is True and freeze['max_output_tokens'] == 4096 and freeze['max_repairs'] == 1
    assert freeze['test_executions_authorized'] is freeze['R5_executions_authorized'] is False
    for name, digest in freeze['code_sha256'].items():
        assert sha(ROOT / name) == digest, name
    assert set(C1_CODE).issubset(freeze['code_sha256'])
    assert (OUT / 'SYSTEM_PROMPT.txt').read_text() == SYSTEM_PROMPT
    report = read(OUT / 'repeat_summary.json')
    assert report['freeze_sha256'] == sha(OUT / 'text2cypher_execution_freeze.json')
    assert report['quality_certified'] is report['plan_acceptance_claimed'] is False
    assert report['test_executions'] == report['R5_question_executions'] == report['template_fallback_calls'] == 0
    assert report['OQ_R4_002_remains_open'] is True and report['pending'] == 21 and report['batch6_started'] is False
    items = [json.loads(line) for line in DEV.read_text().splitlines()]
    item_map = {i['id']: i for i in items}
    ids = list(item_map)
    assert freeze['item_ids'] == ids
    paths = sorted(OUT.glob('round-*'))
    assert [p.name for p in paths] == [f'round-{i:02d}' for i in range(1, len(paths) + 1)]
    assert len(paths) <= 5
    aliases, records = load_fixed_inputs()
    rounds, usage = [], []
    planning = 755.57753
    r4_planning = 5.57753
    for path in paths:
        r = read(path / 'summary.json')
        cases = [read(path / 'questions' / (i + '.json')) for i in ids if (path / 'questions' / (i + '.json')).exists()]
        assert [c['id'] for c in cases] == ids[:len(cases)]
        assert len(list((path / 'questions').glob('*.json'))) == len(cases)
        if len(cases) != 29:
            assert report['stop_reason'] is not None and path == paths[-1]
        round_calls = [read(p) for p in sorted((path / 'usage').glob('call-*.json'))]
        assert len(round_calls) <= 87
        for case in cases:
            assert case['round'] == path.name and case['question'] == item_map[case['id']]['question']
            assert case['category'] == item_map[case['id']]['category']
            assert case['review_method'] == 'AI辅助审核' and case['review_entry'] == ENTRY
            assert case['row_count'] == len(case['rows'])
            assert 0 <= case['attempts'] <= 2
            assert case['score'] == score_result(item_map[case['id']], case, aliases, records)
            if not report['stop_reason']:
                assert case['attempts'] == max(c['logical_attempt'] for c in case['API_calls'])
                asyncio.run(replay_case(case))
        for call in round_calls:
            assert call['position'] == len(usage) + 1
            assert call['round'] == path.name and call['item_id'] in item_map
            assert call['started_unix'] > freeze['created_unix']
            assert call['model'] == 'qwen4-max' and call['latency_seconds'] >= 0
            assert call['cost']['vendor_invoice_CNY'] is None
            assert planning + call['request_ceiling_CNY'] <= 800
            assert r4_planning + call['request_ceiling_CNY'] <= 50
            if type(call['input_tokens']) is int and type(call['output_tokens']) is int:
                cost = (call['input_tokens'] * 10 + call['output_tokens'] * 30) / 1e6
                assert math.isclose(cost, call['cost']['public_rate_estimate_CNY'], abs_tol=1e-12)
                assert call['total_tokens'] == call['input_tokens'] + call['output_tokens']
                assert cost <= call['request_ceiling_CNY']
            else:
                assert call['cost']['public_rate_estimate_CNY'] is None
                cost = call['cost']['unknown_usage_reserve_CNY']
                assert cost == call['request_ceiling_CNY']
            planning += cost
            r4_planning += cost
            usage.append(call)
        for case in cases:
            bound = [usage[p - 1] for p in case['usage_positions']]
            assert len(bound) == len(case['API_calls'])
            for call, event in zip(bound, case['API_calls'], strict=True):
                assert call['item_id'] == case['id'] and call['round'] == path.name == event['round']
                digest = hashlib.sha256(json.dumps(event['messages'], sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()
                assert call['messages_sha256'] == digest
                assert call['request_ceiling_CNY'] == event['request_ceiling_CNY']
        expected = round_summary(path.name, cases, round_calls, r['stop_reason'], ids)
        assert r == expected
        if r['complete']:
            assert r['metrics']['overall']['total'] == 29
            assert r['metrics']['overall']['correctness_denominator'] == 26
        assert r['metrics']['by_category']['mechanism']['result_accuracy'] is None
        rounds.append(r)
    assert len(usage) <= 435
    expected = build_repeat_summary(rounds, usage, report['stop_reason'])
    expected['freeze_sha256'] = sha(OUT / 'text2cypher_execution_freeze.json')
    assert report == expected
    if report['completed_rounds'] != 5:
        assert report['stop_reason'] is not None
    else:
        assert report['executed_questions'] == 145 and report['stop_reason'] is None
    assert (OUT / 'repeat_summary.md').read_text() == render_report(report)
    assert read(OUT / 'budget_live.json') == budget_summary(usage)
    rows, provenance = build_ledger_rows()
    detail_path = ROOT / 'outputs/thesis/numbers_detail.csv'
    detail = csv_rows(detail_path)
    before = guard['prior_detail_rows']
    assert detail[:len(before)] == before and detail[len(before):] == rows
    with detail_path.open('rb') as f:
        assert hashlib.sha256(f.read(guard['prior_detail_bytes'])).hexdigest() == guard['prior_detail_sha256']
    ledger = read(OUT / 'ledger_provenance.json')
    assert ledger['rows'] == provenance and ledger['detail_added'] == len(rows)
    assert ledger['after_sha256'] == sha(detail_path)
    for entry in provenance:
        assert sha(ROOT / entry['source_file']) == entry['source_sha256']
        value = read(ROOT / entry['source_file'])
        for part in entry['source_pointer'].strip('/').split('/'):
            value = value[int(part)] if isinstance(value, list) else value[part]
        assert value == entry['value']
    for name in DOCS:
        before_doc, after = guard['prior_docs'][name], (ROOT / name).read_text()
        if name in DOCS[:2]:
            assert before_doc.splitlines()[0] == after.splitlines()[0]
            assert before_doc.splitlines()[4:] == after.splitlines()[4:]
            assert after.splitlines()[1] == '日期：2026-12-18'
            assert after.splitlines()[2].startswith('当前批次：5（诊断）')
            assert after.splitlines()[3].startswith('剩余待决项数：21')
        else:
            assert after.startswith(before_doc)
            if name == DOCS[2]:
                assert '## AI-R4-004' in after[len(before_doc):]
            else:
                assert '处理结果追加（2026-12-18，AI-R4-004）' in after[len(before_doc):]
                assert '本条未撤' in after[len(before_doc):]
    old_check = check_old_verifier_unchanged_scope(guard)
    write(OUT / 'verify_fix2_after_repeat_scope.json', old_check)
    return {'protected_files': len(guard['protected_sha256']), 'protected_changes': 0,
            'old_R4_file_changes': 0, 'audit_changes': 0, 'batch5_artifact_changes': 0,
            'C1_code_changes': 0, 'prompt_changes': 0, 'test_or_R5_executions': 0,
            'completed_rounds': report['completed_rounds'], 'executed_questions': report['executed_questions'],
            'API_requests': len(usage), 'unknown_usage_calls': report['budget']['unknown_usage_calls'],
            'summary_recomputed': True, 'freeze_precedes_API': True, 'main_changed': 0,
            'detail_added': len(rows), 'historical_detail_changes': 0,
            'old_verify_fix2_before_repeat': 'passed', 'old_verify_fix2_after_repeat': old_check['after_repeat'],
            'pending': 21, 'OQ_R4_002_remains_open': True, 'batch6_started': False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--preflight', action='store_true')
    args = parser.parse_args()
    if args.preflight:
        preflight()
        return 0
    result = verify()
    write(OUT / 'verification.json', result)
    print(f"repeat_guard: protected_files={result['protected_files']}; protected_changes=0; C1_code_changes=0; prompt_changes=0; old_R4_file_changes=0; audit_changes=0; batch5_artifact_changes=0")
    print(f"repeat_verify: rounds={result['completed_rounds']}/5; questions={result['executed_questions']}/145; API_requests={result['API_requests']}; unknown_usage={result['unknown_usage_calls']}; summary_recomputed=true; test_or_R5_executions=0")
    print(f"repeat_ledger: main_changed=0; detail_added={result['detail_added']}; historical_detail_changes=0; pending=21; batch6_started=false")
    print(f"prior_fix2_verifier: before_repeat=passed; after_repeat={result['old_verify_fix2_after_repeat']}; old_verifier_changes=0")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
