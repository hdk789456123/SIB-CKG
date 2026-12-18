"""Read-only C1 verification: immutable inputs, archived replay and exact recomputation.

Archived replay is a software consistency check, not a new evaluation. No model,
network, DB, benchmark test or R5 runner is invoked by this verifier.
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.tools.text2cypher import SYSTEM_PROMPT, Text2Cypher  # noqa: E402
from scripts.eval_text2cypher_dev import DEV, sha  # noqa: E402
from scripts.eval_text2cypher_dev_fix2 import (  # noqa: E402
    CODE,
    OLD_PROMPT_SHA,
    STATES,
    comparison_rows,
    interpretation,
    render_report,
    summarize,
)
from scripts.score_text2cypher_execution_fix import (  # noqa: E402
    SCORING_POLICY,
    load_fixed_inputs,
    score_result,
)


def read(path):
    return json.loads(Path(path).read_text())


def csv_rows(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def inventory(prefix, hashes=False):
    paths = [p for p in (ROOT / prefix).rglob('*') if p.is_file() and OUT not in p.parents]
    return {str(p.relative_to(ROOT)): sha(p) for p in paths} if hashes else {str(p.relative_to(ROOT)) for p in paths}


async def replay_case(case):
    """Feed only archived outputs/DB results through C1 to validate logical attempts."""
    responses, reads = list(case['API_calls']), list(case['neo4j_reads'])

    class ArchivedBackend:
        async def complete(self, messages):
            assert responses, 'unrecorded request during replay'
            event = responses.pop(0)
            assert messages == event['messages']
            if 'error' in event:
                error = type(event['error_type'], (Exception,), {})
                raise error(event['error'])
            return event['response_text'], {'finish_reason': event['finish_reason']}

    class ArchivedReader:
        def read(self, cypher, parameters=None, *, timeout_s=10):
            assert reads, 'unrecorded read during replay'
            event = reads.pop(0)
            assert event['cypher'] == cypher and event['parameters'] == parameters
            if 'error' in event:
                matching = next(e for e in case['errors'] if e.endswith(event['error'][:300]))
                exception = type(matching.split(':', 1)[0], (Exception,), {})
                raise exception(event['error'])
            assert event['returned_rows'] == len(case['rows'])
            return case['rows']

    result = await Text2Cypher(ArchivedBackend(), ArchivedReader(), max_repairs=1).run(case['question'])
    assert not responses and not reads
    for key in ['status', 'attempts', 'cypher', 'rows', 'errors']:
        assert getattr(result, key) == case[key], (case['id'], key)


def verify():
    guard = read(OUT / 'fix2_guard.json')
    for name, digest in guard['protected_sha256'].items():
        assert sha(ROOT / name) == digest, 'protected file changed: ' + name
    for prefix in ['data/gold', 'data/benchmark', 'data/kg', 'outputs/eval/r4', 'outputs/eval/r5', 'outputs/eval/r2b/batch5-20261218']:
        assert inventory(prefix) == {n for n in guard['protected_sha256'] if n.startswith(prefix + '/')}, prefix
    assert inventory('outputs/audit', hashes=True) == guard['audit_sha256']
    assert sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'outputs/audit').rglob('*') if p.is_dir()) == guard['audit_dirs']
    for name, entry in guard['mutable_code'].items():
        assert sha(ROOT / name) == entry['after_sha256'] != entry['before_sha256'] and entry['reason']
    freeze = read(OUT / 'text2cypher_execution_freeze.json')
    assert freeze['fix_guard_sha256_before_API'] == sha(OUT / 'fix2_guard.json')
    assert freeze['dev_sha256'] == guard['dev_sha256'] == sha(DEV)
    assert freeze['prompt_sha256'] == hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() == OLD_PROMPT_SHA
    assert read(ROOT / 'outputs/eval/r4/text2cypher_execution_freeze.json')['prompt_sha256'] == OLD_PROMPT_SHA
    assert (OUT / 'SYSTEM_PROMPT.txt').read_text() == SYSTEM_PROMPT
    for name in CODE:
        assert freeze['code_sha256'][name] == sha(ROOT / name), 'frozen code changed: ' + name
    assert freeze['scoring_policy'] == SCORING_POLICY
    assert freeze['call_json_max_retries'] == 2 and freeze['max_logical_attempts'] == 2
    assert freeze['call_json_retry_feedback'] == 'Return one valid JSON object only.'
    assert freeze['max_total_API_requests'] == 87 and freeze['SDK_max_retries'] == 0
    assert freeze['template_fallback'] is False and freeze['R5_or_test_execution_authorized'] is False
    report = read(OUT / 'text2cypher_dev_execution.json')
    assert report['freeze_sha256'] == sha(OUT / 'text2cypher_execution_freeze.json')
    assert report['executed_questions'] == 29 and report['stop_reason'] is None and report['unrun_ids'] == []
    assert report['test_executions'] == report['R5_question_executions'] == report['template_fallback_calls'] == 0
    assert report['scoring_policy'] == SCORING_POLICY
    assert report['quality_certified'] is report['plan_acceptance_claimed'] is False
    items = {i['id']: i for i in [json.loads(line) for line in DEV.read_text().splitlines()]}
    cases = report['cases']
    assert [c['id'] for c in cases] == freeze['item_ids'] == list(items)
    assert len(list((OUT / 'questions').glob('*.json'))) == 29
    aliases, records = load_fixed_inputs()
    for case in cases:
        assert case == read(OUT / 'questions' / (case['id'] + '.json'))
        assert case['question'] == items[case['id']]['question'] and case['category'] == items[case['id']]['category']
        assert case['score'] == score_result(items[case['id']], case, aliases, records)
        assert 1 <= case['attempts'] <= 2 and case['row_count'] == len(case['rows']) and case['status'] in STATES
        assert case['review_method'] == 'AI辅助审核' and case['review_entry'] == 'AI-R4-003'
        assert case['attempts'] == max(c['logical_attempt'] for c in case['API_calls'])
        asyncio.run(replay_case(case))
    usage = [read(p) for p in sorted((OUT / 'usage').glob('call-*.json'))]
    assert [c['position'] for c in usage] == list(range(1, len(usage) + 1))
    assert len(usage) == sum(len(c['API_calls']) for c in cases) <= 87
    assert min(c['started_unix'] for c in usage) > freeze['created_unix']
    planning = 753.33706
    r4_planning = 3.33706
    for call in usage:
        assert planning + call['request_ceiling_CNY'] <= 800
        assert r4_planning + call['request_ceiling_CNY'] <= 50
        assert call['cost']['vendor_invoice_CNY'] is None and call['latency_seconds'] >= 0
        if type(call['input_tokens']) is int and type(call['output_tokens']) is int:
            assert call['total_tokens'] == call['input_tokens'] + call['output_tokens']
            cost = (call['input_tokens'] * 10 + call['output_tokens'] * 30) / 1e6
            assert math.isclose(cost, call['cost']['public_rate_estimate_CNY'], abs_tol=1e-12)
            assert cost <= call['request_ceiling_CNY']
        else:
            assert call['cost']['public_rate_estimate_CNY'] is None
            cost = call['cost']['unknown_usage_reserve_CNY']
            assert cost == call['request_ceiling_CNY']
        planning += cost
        r4_planning += cost
    for case in cases:
        bound = [usage[p - 1] for p in case['usage_positions']]
        assert len(bound) == len(case['API_calls'])
        for call, event in zip(bound, case['API_calls'], strict=True):
            assert call['item_id'] == case['id'] and call['model'] == 'qwen4-max'
            digest = hashlib.sha256(json.dumps(event['messages'], sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()
            assert call['messages_sha256'] == digest
            assert call['request_ceiling_CNY'] == event['request_ceiling_CNY']
    recomputed = summarize(cases, usage)
    assert recomputed['metrics'] == report['metrics'] and recomputed['budget'] == report['budget']
    assert read(OUT / 'budget_live.json') == report['budget']
    assert report['metrics']['overall']['correctness_denominator'] == 26
    assert report['metrics']['by_category']['mechanism']['result_accuracy'] is None
    assert report['interpretation'] == interpretation(report['metrics'])
    assert (OUT / 'text2cypher_dev_execution.md').read_text() == render_report(report)
    expected_csv = [{k: '' if v is None else str(v) for k, v in row.items()} for row in comparison_rows(cases)]
    assert csv_rows(OUT / 'comparison_with_AI-R4-001_and_002.csv') == expected_csv
    totals = read(OUT / 'usage_totals.json')
    for key in ['input_tokens', 'output_tokens', 'total_tokens']:
        values = [c[key] for c in usage]
        assert totals[key] == (sum(values) if all(type(v) is int for v in values) else None)
    spec = importlib.util.spec_from_file_location('fix2_ledger', OUT / 'append_ledger.py')
    ledger = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ledger)
    rows, provenance = ledger.build_rows()
    detail = csv_rows(ROOT / 'outputs/thesis/numbers_detail.csv')
    before = guard['prior_detail_rows']
    assert detail[:len(before)] == before and detail[len(before):] == rows
    lp = read(OUT / 'ledger_provenance.json')
    assert lp['rows'] == provenance and lp['detail_added'] == len(rows)
    assert lp['after_detail_sha256'] == sha(ROOT / 'outputs/thesis/numbers_detail.csv')
    for row in provenance:
        assert sha(ROOT / row['source_file']) == row['source_sha256']
    recovered = report['interpretation']['recovered']
    pending = 20 if recovered else 21
    for name, before_doc in guard['prior_docs'].items():
        after = (ROOT / name).read_text()
        if 'HANDOFF' in name or 'reinforcement-plan-v2' in name:
            assert after.splitlines()[0] == before_doc.splitlines()[0]
            assert after.splitlines()[4:] == before_doc.splitlines()[4:]
            assert after.splitlines()[1] == '日期：2026-12-18'
            assert after.splitlines()[2].startswith('当前批次：5（修复二）')
            assert after.splitlines()[3].startswith(f'剩余待决项数：{pending}')
        elif 'OPEN_QUESTIONS' in name:
            if recovered:
                assert after == before_doc
            else:
                assert after.startswith(before_doc) and '## OQ-R4-002' in after[len(before_doc):]
        else:
            assert after.startswith(before_doc) and '## AI-R4-003' in after[len(before_doc):]
    old_batch5 = read(ROOT / 'outputs/eval/r2b/batch5-20261218/batch5_guard.json')
    mismatches = sorted(n for n, digest in old_batch5['protected_sha256'].items() if sha(ROOT / n) != digest)
    assert mismatches == ['backend/infrastructure/tools/text2cypher.py']
    return {'protected_files': len(guard['protected_sha256']), 'protected_changes': 0,
            'old_R4_changes': 0, 'old_fix_changes': 0, 'audit_changes': 0, 'batch5_artifact_changes': 0,
            'frozen_prompt_matches_AI_R4_001': True, 'old_batch5_guard_expected_mismatches': mismatches,
            'executed_questions': 29, 'logical_attempts': sum(c['attempts'] for c in cases),
            'API_requests': len(usage), 'max_API_per_question': max(len(c['API_calls']) for c in cases),
            'report_recomputed_from_questions_and_usage': True, 'recovered': recovered,
            'test_or_R5_executions': 0, 'main_ledger_changes': 0, 'detail_added': len(rows),
            'historical_detail_changes': 0, 'pending': pending, 'batch6_started': False}


def main():
    result = verify()
    (OUT / 'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(f"fix2_guard: protected_files={result['protected_files']}; protected_changes=0; old_R4_changes=0; old_fix_changes=0; audit_changes=0; batch5_artifact_changes=0")
    print(f"fix2_execution: dev=29; API_requests={result['API_requests']}; max_API_per_question={result['max_API_per_question']}; report_recomputed=true; test_or_R5_executions=0; recovered={str(result['recovered']).lower()}")
    print(f"fix2_ledger: main_changed=0; detail_added={result['detail_added']}; historical_detail_changes=0; pending={result['pending']}; batch6_started=false")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
