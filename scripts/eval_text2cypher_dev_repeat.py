"""AI-R4-004: preregistered five sequential C1 dev29 samples, never resume/rerun.

Only this new runner and the new read-only verifier are added. Production prompt,
component, scorer, database and frozen dev remain identical to AI-R4-003.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import importlib.util
import json
import logging
import math
import statistics
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.eval_text2cypher_dev import DEV, GRAPH, aggregate, sha, write
from scripts.eval_text2cypher_dev_fix2 import CODE as C1_CODE
from scripts.eval_text2cypher_dev_fix2 import DEV_SHA, OLD_PROMPT_SHA, STATES
from scripts.score_text2cypher_execution_fix import SCORING_POLICY, load_fixed_inputs, score_result

OUT = ROOT / 'outputs/eval/r4/repeat-20261218'
FIX2 = ROOT / 'outputs/eval/r4/fix2-20261218'
ENTRY = 'AI-R4-004'
N = 5
VERIFIER = OUT / 'verify_repeat.py'
DOCS = ['docs/HANDOFF_CODEX.md', 'docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md',
        'docs/thesis_planning/2026-12-15-ai-assisted-review-register.md', 'docs/thesis_planning/OPEN_QUESTIONS.md']
PREFIXES = ['backend', 'scripts', 'tests', 'data/gold', 'data/benchmark', 'data/kg',
            'outputs/eval/r4', 'outputs/eval/r5', 'outputs/eval/r2b/batch5-20261218']
ANALYSIS_POLICY = {
    'N': 5, 'order': 'dev.jsonl original order in every round; independent fresh component; sequential rounds',
    'metrics': 'each complete round: ok/29 and correct/26; mechanism excluded; no pooled-rate replacement',
    'descriptive_statistics': 'complete rounds only: arithmetic mean, sample SD (ddof=1), min, max for counts and rates; no significance testing',
    'partial_round': 'keep every attempted question and call; partial-round metrics disclosed separately; never impute missing questions or replace round',
    'comparison': 'all five rounds and AI-R4-001/002/003 side by side; 001 original and fixed-score correctness disclosed',
    'range_rule': 'only if all 5 rounds complete and observed ok-count range contains BOTH 18 and 7: single-round differences lie in observed run-to-run range; otherwise state not covered; neither branch establishes cause',
    'forbidden': 'no prompt/code changes, no result-driven early stopping, selection, extra round, retry of round, test or R5 execution',
    'claims': 'n=5 descriptive evidence only; OQ-R4-002 stays open; quality_certified=false; plan_acceptance_claimed=false',
}


def read(p):
    return json.loads(Path(p).read_text())


def file_sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def inventory(prefix):
    return {str(p.relative_to(ROOT)): file_sha(p) for p in sorted((ROOT / prefix).rglob('*'))
            if p.is_file() and OUT not in p.parents and (prefix not in ['backend', 'scripts', 'tests'] or '__pycache__' not in p.parts)}


def csv_rows(p):
    with Path(p).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def old_verifier_readonly():
    spec = importlib.util.spec_from_file_location('immutable_fix2_verify', FIX2 / 'verify_fix2.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.verify()  # main() writes old verification files, so must never call it.


def prepare():
    if OUT.exists():
        raise FileExistsError('new repeat package already exists; do not recreate or resume')
    prior_check = old_verifier_readonly()  # before the new directory invalidates old inventory
    protected = {}
    for prefix in PREFIXES:
        protected.update(inventory(prefix))
    for name in ['.env', 'outputs/thesis/numbers.csv', 'Makefile', 'pyproject.toml', 'README.md']:
        protected[name] = file_sha(ROOT / name)
    detail = ROOT / 'outputs/thesis/numbers_detail.csv'
    guard = {'review_entry': ENTRY, 'created_unix': time.time(), 'protected_sha256': protected,
             'prefixes': PREFIXES, 'audit_sha256': inventory('outputs/audit'),
             'audit_dirs': sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'outputs/audit').rglob('*') if p.is_dir()),
             'prior_docs': {n: (ROOT / n).read_text() for n in DOCS},
             'prior_detail_sha256': file_sha(detail), 'prior_detail_rows': csv_rows(detail),
             'prior_detail_bytes': detail.stat().st_size, 'dev_sha256': sha(DEV),
             'old_verifier_before_repeat': prior_check,
             'old_verifier_scope_limit': 'verify_fix2 additionally requires no new R4 paths and exact old ledger tail/status lines; new authorized directory/appends invalidate those historical assertions. No old verifier or snapshot modified.'}
    assert guard['dev_sha256'] == DEV_SHA
    OUT.mkdir(parents=True)
    write(OUT / 'repeat_guard.json', guard)
    write(OUT / 'verify_fix2_before_repeat.json', prior_check)
    print(f'repeat_guard: protected_files={len(protected)}; audit_files={len(guard["audit_sha256"])}; C1_code_changes=0; prior_fix2_readonly=passed; API_calls=0')


def budget_summary(calls):
    started = [c for c in calls if c['status'] != 'blocked_before_invoke']
    known = math.fsum(c['cost']['public_rate_estimate_CNY'] for c in started if c['cost']['public_rate_estimate_CNY'] is not None)
    unknown = [c for c in started if c['cost']['public_rate_estimate_CNY'] is None]
    reserve = math.fsum(c['cost']['unknown_usage_reserve_CNY'] for c in unknown)
    prior = {'AI-R4-001': 1.68946, 'AI-R4-002': 1.64760, 'AI-R4-003': 2.24047}
    prior_sum = math.fsum(prior.values())
    return {'actual_API_requests': len(started), 'known_public_rate_subtotal_CNY': known,
            'unknown_usage_calls': len(unknown), 'unknown_usage_reserve_CNY': reserve,
            'batch_public_rate_total_CNY': known if not unknown else None,
            'batch_planning_total_CNY': known + reserve, 'vendor_invoice_CNY': None,
            'historical_vendor_invoice_CNY': None, 'historical_planning_reservation_CNY': 750,
            'previous_R4_public_rate_CNY': prior, 'previous_R4_public_rate_total_CNY': prior_sum,
            'combined_R4_planning_CNY': prior_sum + known + reserve, 'combined_R4_stop_CNY': 50,
            'global_cap_CNY': 800, 'global_planning_total_CNY': 750 + prior_sum + known + reserve,
            'maximum_API_requests': 435, 'unknown_invoice_is_not_zero': True}


def round_summary(label, cases, calls, stop_reason, item_ids):
    metrics = aggregate(cases)
    for category, group in [('overall', metrics['overall']), *metrics['by_category'].items()]:
        group['status_counts'] = {state: sum(c['status'] == state and (category == 'overall' or c['category'] == category) for c in cases) for state in STATES}
    metrics['logical_attempts'] = sum(c['attempts'] for c in cases)
    tokens = {key: sum(c[key] for c in calls) if all(type(c[key]) is int for c in calls) else None
              for key in ['input_tokens', 'output_tokens', 'total_tokens']}
    return {'round': label, 'review_entry': ENTRY, 'review_method': 'AI辅助审核',
            'quality_certified': False, 'plan_acceptance_claimed': False,
            'expected_questions': 29, 'executed_questions': len(cases),
            'complete': len(cases) == 29 and stop_reason is None, 'stop_reason': stop_reason,
            'unrun_ids': [i for i in item_ids if i not in {c['id'] for c in cases}],
            'metrics': metrics, 'tokens': tokens, 'budget': budget_summary(calls)}


def descriptive(values):
    return {'n': len(values), 'mean': statistics.mean(values) if values else None,
            'sample_SD': statistics.stdev(values) if len(values) > 1 else None,
            'min': min(values) if values else None, 'max': max(values) if values else None}


def baseline_table():
    rows = []
    paths = [('AI-R4-001', ROOT / 'outputs/eval/r4/text2cypher_dev_execution.json'),
             ('AI-R4-002', ROOT / 'outputs/eval/r4/fix-20261218/text2cypher_dev_execution.json'),
             ('AI-R4-003', FIX2 / 'text2cypher_dev_execution.json')]
    fixed_old = read(ROOT / 'outputs/eval/r4/fix-20261218/old_result_rescore.json')
    for label, path in paths:
        r = read(path)
        g = r['metrics']['overall']
        correct = fixed_old['new_metrics']['overall']['correct'] if label == 'AI-R4-001' else g['correct']
        rows.append({'run': label, 'ok': g['ok'], 'executable_rate': g['ok'] / 29,
                     'original_correct': g['correct'], 'fixed_policy_correct': correct,
                     'fixed_policy_result_accuracy': correct / 26, 'source_file': str(path.relative_to(ROOT))})
    return rows


def build_repeat_summary(rounds, calls, stop_reason):
    complete = [r for r in rounds if r['complete']]
    stats = {key: descriptive([r['metrics']['overall'][key] for r in complete])
             for key in ['ok', 'executable_rate', 'correct', 'result_accuracy']}
    all_done = len(complete) == N and len(rounds) == N and stop_reason is None
    coverage = None if not all_done else stats['ok']['min'] <= 7 and stats['ok']['max'] >= 18
    conclusion = ('单轮差异处于观察到的 run-to-run 波动内，不能以单轮结果归因于 prompt 改动'
                  if coverage else '5轮ok范围未同时覆盖AI-R4-001的18/29与AI-R4-002的7/29；如实保留，不作额外因果结论'
                  if all_done else '预算/运行门停止，未得到完整5轮范围；仅披露已完成轮次，不补跑、不作因果结论')
    return {'review_entry': ENTRY, 'review_method': 'AI辅助审核', 'date': '2026-12-18',
            'quality_certified': False, 'plan_acceptance_claimed': False, 'planned_rounds': N,
            'started_rounds': len(rounds), 'completed_rounds': len(complete), 'all_rounds_complete': all_done,
            'executed_questions': sum(r['executed_questions'] for r in rounds),
            'stop_reason': stop_reason, 'analysis_policy': ANALYSIS_POLICY, 'scoring_policy': SCORING_POLICY,
            'rounds': rounds, 'descriptive_statistics_complete_rounds': stats,
            'baseline_comparison': baseline_table(), 'range_covers_both_001_002_ok': coverage,
            'conclusion': conclusion, 'budget': budget_summary(calls),
            'OQ_R4_002_remains_open': True, 'pending': 21, 'test_executions': 0,
            'R5_question_executions': 0, 'template_fallback_calls': 0, 'batch6_started': False}


def render_report(report):
    lines = ['# C1 dev29五轮固定配置重复采样（AI-R4-004）', '',
             'AI辅助审核；quality_certified=false；plan_acceptance_claimed=false；OQ-R4-002保留，剩余待决21。',
             'C1配置与AI-R4-003完全相同；qwen4-max、temperature=0.0、disable_thinking=true、max_output_tokens=4096、max_repairs=1。',
             '固定原题序，各轮独立；一次call_json计一个逻辑attempt，内部恢复默认JSON重试。逐请求记录usage；无模板回退、test/R5运行。',
             '总请求硬门435；每轮沿用C1的87请求硬门；原生DB/transport修复均在门内。预算停止保留部分轮次，不补跑。', '',
             '|轮次|题数|ok/29|correct/26|API|input|output|公开价CNY|', '|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in report['rounds']:
        g = r['metrics']['overall']
        lines.append(f"|{r['round']}|{r['executed_questions']}|{g['ok']}/29|{g['correct']}/26|{r['budget']['actual_API_requests']}|{r['tokens']['input_tokens']}|{r['tokens']['output_tokens']}|{r['budget']['known_public_rate_subtotal_CNY']:.7f}|")
        if not r['complete']:
            lines.append(f"部分轮次：{r['round']}仅执行{r['executed_questions']}题，实际分母见JSON；不纳入完整轮描述统计。")
    lines += ['', '|指标|n|均值|样本SD (ddof=1)|min|max|', '|---|---:|---:|---:|---:|---:|']
    for key, s in report['descriptive_statistics_complete_rounds'].items():
        lines.append(f"|{key}|{s['n']}|{s['mean']}|{s['sample_SD']}|{s['min']}|{s['max']}|")
    lines += ['', '仅n=5描述性统计，不做显著性检验，不证明根因；不挑最好轮。若用于论文dev测度，采用5轮均值±样本SD并附全部逐轮明细。',
              report['conclusion'], '', '|既有单轮|ok/29|原口径correct|固定新口径correct/26|', '|---|---:|---:|---:|']
    for b in report['baseline_comparison']:
        lines.append(f"|{b['run']}|{b['ok']}/29|{b['original_correct']}|{b['fixed_policy_correct']}/26|")
    lines += ['', '机理3题不进正确率分母。001原始与新口径分数并列，不改旧报告/分数。',
              '轮间未查看结果调整，未改prompt/代码/题面/rubric/gold/图谱；没有新增轮或重跑单题。',
              '历史750是规划预留，不是实测消费；前3轮R4公开价5.57753另计。平台账单未知保持null/unknown，不记0。',
              '```json', json.dumps(report['budget'], ensure_ascii=False, indent=2), '```', '',
              '旧verify_fix2在本轮开始前只读运行通过。其全R4目录清单和精确账本末尾断言不支持新增repeat目录/追加行/新状态行；新校验器保留原检查失败原因并独立证明旧代码、冻结产物和旧账本前缀未变，旧verifier/快照不改。',
              f"停止原因={report['stop_reason']}；完整轮={report['completed_rounds']}/5；本轮完成即停，不进入批次6。", '']
    return '\n'.join(lines)


async def execute():
    from backend.config.settings import AppSettings
    from backend.config.v2_features import V2FeatureSettings
    from backend.infrastructure.ai.model_usage import UsagePersistenceError, capture_model_usage
    from backend.infrastructure.graph.kg_store import Neo4jGraphStore
    from backend.infrastructure.ingestion.llm_extraction.client import OpenAICompatibleBackend
    from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
    from backend.infrastructure.tools.text2cypher import SYSTEM_PROMPT, Text2Cypher

    freeze_path = OUT / 'text2cypher_execution_freeze.json'
    if freeze_path.exists() or any(OUT.glob('round-*')):
        raise FileExistsError('one N=5 sampling sequence only; no resume/repeat')
    guard = read(OUT / 'repeat_guard.json')
    for name, digest in guard['protected_sha256'].items():
        if file_sha(ROOT / name) != digest:
            raise ValueError('protected file changed: ' + name)
    assert sha(DEV) == DEV_SHA
    prompt_sha = hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest()
    assert prompt_sha == OLD_PROMPT_SHA
    items = [json.loads(line) for line in DEV.read_text().splitlines()]
    assert len(items) == 29 and all(i['split'] == 'dev' and i['verified'] == 1 for i in items)
    prior_freeze = read(FIX2 / 'text2cypher_execution_freeze.json')
    for name, digest in prior_freeze['code_sha256'].items():
        assert sha(ROOT / name) == digest, 'C1 changed: ' + name
    settings, features = AppSettings(), V2FeatureSettings()
    llm = ExtractionSettings(_env_file=None, base_url=settings.openai_base_url,
                             api_key=settings.openai_api_key, model=settings.chat_primary_model)
    assert llm.model == 'qwen4-max' and llm.temperature == 0.0
    assert llm.disable_thinking is True and llm.max_output_tokens == 4096
    aliases, records = load_fixed_inputs()
    code_names = [*C1_CODE, 'scripts/eval_text2cypher_dev_repeat.py', str(VERIFIER.relative_to(ROOT))]
    code = {name: sha(ROOT / name) for name in code_names}
    freeze = {'review_entry': ENTRY, 'review_method': 'AI辅助审核', 'created_unix': time.time(),
              'N': N, 'dev_sha256': sha(DEV), 'item_ids': [i['id'] for i in items],
              'code_sha256': code, 'prompt_sha256': prompt_sha, 'prior_C1_freeze_sha256': sha(FIX2 / 'text2cypher_execution_freeze.json'),
              'repeat_guard_sha256': sha(OUT / 'repeat_guard.json'), 'scoring_policy': SCORING_POLICY,
              'analysis_policy': ANALYSIS_POLICY, 'model': llm.model, 'temperature': llm.temperature,
              'disable_thinking': llm.disable_thinking, 'max_output_tokens': llm.max_output_tokens,
              'max_repairs': 1, 'max_logical_attempts': 2, 'call_json_max_retries': 2,
              'retry_feedback': 'Return one valid JSON object only.', 'SDK_max_retries': 0,
              'maximum_API_requests': 435, 'maximum_API_requests_per_round': 87,
              'budget_policy': {**budget_summary([]), 'price_source': 'outputs/eval/r5/batch2-20261216/prices.json',
                                'price_source_sha256': sha(ROOT / 'outputs/eval/r5/batch2-20261216/prices.json'),
                                'input_CNY_per_million': 10, 'output_CNY_per_million': 30,
                                'unknown_usage_reserve': 'UTF8 message bytes+1024 input token ceiling plus max_output_tokens at frozen public rates'},
              'neo4j_uri': 'bolt://127.0.0.1:7687',
              'graph_sha256': {name: sha(GRAPH / name) for name in ['nodes.jsonl', 'edges.jsonl']},
              'quality_certified': False, 'plan_acceptance_claimed': False,
              'test_executions_authorized': False, 'R5_executions_authorized': False}
    write(freeze_path, freeze)
    (OUT / 'SYSTEM_PROMPT.txt').write_text(SYSTEM_PROMPT)
    secrets = [settings.openai_api_key, features.neo4j_password]

    def sanitized(value):
        text = str(value)
        for secret in secrets:
            if secret:
                text = text.replace(secret, '[REDACTED]')
        return text

    calls, rounds = [], []
    current = {'round': None, 'item': None, 'ceiling': None, 'logical': 0, 'last_prompt': None, 'round_start': 0}
    question_calls, reads = [], []

    def sink(position, call):
        inputs, outputs = call.get('input_tokens'), call.get('output_tokens')
        known = type(inputs) is int and type(outputs) is int
        call.update(round=current['round'], item_id=current['item'], request_ceiling_CNY=current['ceiling'], cost={
            'public_rate_estimate_CNY': (inputs * 10 + outputs * 30) / 1e6 if known else None,
            'unknown_usage_reserve_CNY': 0.0 if known else current['ceiling'], 'vendor_invoice_CNY': None})
        call['latency_seconds'] = call.get('finished_unix', time.time()) - call['started_unix']
        if position > len(calls):
            calls.append(call)
        else:
            calls[position - 1] = call
        write(OUT / current['round'] / 'usage' / f'call-{position:04d}.json', call)
        write(OUT / 'budget_live.json', budget_summary(calls))

    class ObservedBackend(OpenAICompatibleBackend):
        async def complete(self, messages):
            ceiling = (sum(len(m['content'].encode()) for m in messages) + 1024) * 10 / 1e6 + llm.max_output_tokens * 30 / 1e6
            current['ceiling'] = ceiling
            b = budget_summary(calls)
            if b['global_planning_total_CNY'] + ceiling > 800 or b['combined_R4_planning_CNY'] + ceiling > 50:
                raise UsagePersistenceError('budget_gate_before_API')
            if len(calls) >= 435 or len(calls) - current['round_start'] >= 87:
                raise UsagePersistenceError('authorized_request_ceiling_before_API')
            if current['last_prompt'] != messages[1]['content']:
                current['logical'] += 1
                current['last_prompt'] = messages[1]['content']
            if current['logical'] > 2:
                raise UsagePersistenceError('two_logical_attempt_limit')
            start = time.perf_counter()
            event = {'round': current['round'], 'item_id': current['item'], 'logical_attempt': current['logical'],
                     'API_index_within_question': len(question_calls) + 1, 'started_unix': time.time(),
                     'request_ceiling_CNY': ceiling, 'messages': messages}
            try:
                content, usage = await super().complete(messages)
                event.update(response_text=content, finish_reason=usage.get('finish_reason'))
                return content, usage
            except Exception as error:
                event.update(error_type=type(error).__name__, error=sanitized(error))
                raise
            finally:
                event['latency_seconds'] = time.perf_counter() - start
                question_calls.append(event)

    class ObservedReader:
        def __init__(self, reader):
            self.reader = reader

        def read(self, cypher, parameters=None, *, timeout_s=10.0):
            start = time.perf_counter()
            event = {'cypher': cypher, 'parameters': parameters}
            try:
                rows = self.reader.read(cypher, parameters, timeout_s=timeout_s)
                event['returned_rows'] = len(rows)
                return rows
            except Exception as error:
                event['error'] = sanitized(error)
                raise
            finally:
                event['latency_seconds'] = time.perf_counter() - start
                reads.append(event)

    reader = Neo4jGraphStore('bolt://127.0.0.1:7687', features.neo4j_user, features.neo4j_password)
    stop_reason = None
    try:
        counts = {'nodes': reader.read('MATCH (n) RETURN count(n) AS n')[0]['n'],
                  'edges': reader.read('MATCH ()-[r]->() RETURN count(r) AS n')[0]['n'],
                  'measurements': reader.read('MATCH (n:Measurement) RETURN count(n) AS n')[0]['n']}
        write(OUT / 'neo4j_preflight.json', {'status': 'connected', 'API_calls': 0, **counts})
        assert counts == {'nodes': 51091, 'edges': 106626, 'measurements': 34942}
        with capture_model_usage(sink=sink):
            for number in range(1, N + 1):
                label = f'round-{number:02d}'
                current['round'], current['round_start'] = label, len(calls)
                (OUT / label / 'questions').mkdir(parents=True)
                (OUT / label / 'usage').mkdir()
                component = Text2Cypher(ObservedBackend(llm, usage_component='text2cypher', request_scoped_client=True),
                                        ObservedReader(reader), max_repairs=1)
                cases = []
                for item in items:
                    current['item'], current['logical'], current['last_prompt'] = item['id'], 0, None
                    question_calls, reads = [], []
                    start, before = time.perf_counter(), len(calls)
                    try:
                        result = asdict(await component.run(item['question']))
                    except Exception as error:
                        result = {'question': item['question'], 'cypher': None, 'rows': [], 'status': 'error',
                                  'attempts': current['logical'], 'errors': [f'{type(error).__name__}: {sanitized(error)}']}
                        if isinstance(error, UsagePersistenceError):
                            stop_reason = f'{label}/{item["id"]}: {sanitized(error)}'
                    result['errors'] = [sanitized(e) for e in result['errors']]
                    case = {'round': label, 'id': item['id'], 'category': item['category'], **result,
                            'row_count': len(result['rows']), 'latency_seconds': time.perf_counter() - start,
                            'API_calls': question_calls, 'neo4j_reads': reads,
                            'usage_positions': list(range(before + 1, len(calls) + 1)),
                            'review_method': 'AI辅助审核', 'review_entry': ENTRY}
                    case['score'] = score_result(item, case, aliases, records)
                    write(OUT / label / 'questions' / (item['id'] + '.json'), case)
                    cases.append(case)
                    print(f'repeat_progress: round={number}/5; questions={len(cases)}/29; total_API={len(calls)}', flush=True)
                    if stop_reason:
                        break
                summary = round_summary(label, cases, calls[current['round_start']:], stop_reason, [i['id'] for i in items])
                write(OUT / label / 'summary.json', summary)
                rounds.append(summary)
                if any(sha(ROOT / name) != digest for name, digest in code.items()):
                    stop_reason = 'frozen_code_changed_between_rounds'
                if sha(DEV) != DEV_SHA:
                    stop_reason = 'frozen_dev_changed_between_rounds'
                if stop_reason:
                    break
    except Exception as error:
        stop_reason = f'{type(error).__name__}: {sanitized(error)}'
        write(OUT / 'failure.json', {'stop_reason': stop_reason})
    finally:
        reader.close()
    report = build_repeat_summary(rounds, calls, stop_reason)
    report['freeze_sha256'] = sha(freeze_path)
    write(OUT / 'repeat_summary.json', report)
    (OUT / 'repeat_summary.md').write_text(render_report(report))
    b = report['budget']
    print(f'repeat_execution: rounds={report["completed_rounds"]}/5; questions={report["executed_questions"]}/145; API_calls={len(calls)}; unknown_usage={b["unknown_usage_calls"]}; public_rate_CNY={b["known_public_rate_subtotal_CNY"]:.7f}; stop_reason={stop_reason}; test_or_R5_executions=0', flush=True)
    for r in rounds:
        g = r['metrics']['overall']
        print(f'{r["round"]}: ok={g["ok"]}/29; correct={g["correct"]}/26; API_calls={r["budget"]["actual_API_requests"]}; public_rate_CNY={r["budget"]["known_public_rate_subtotal_CNY"]:.7f}', flush=True)
    for key in ['ok', 'correct']:
        s = report['descriptive_statistics_complete_rounds'][key]
        print(f'repeat_{key}: mean={s["mean"]}; sample_SD={s["sample_SD"]}; min={s["min"]}; max={s["max"]}; n={s["n"]}', flush=True)
    return 0


def build_ledger_rows():
    report = read(OUT / 'repeat_summary.json')
    rows, provenance = [], []
    command = '/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/eval_text2cypher_dev_repeat.py execute'

    def add(name, value, source, pointer, unit='count', status='measured-ai-assisted-not-certified'):
        text = 'unknown' if value is None else str(value).lower() if isinstance(value, bool) else str(value)
        if value is None:
            status = 'unknown-not-zero'
        rows.append({'metric': 'r4_repeat_AI_R4_004_' + name + '_20261218', 'value': text, 'unit': unit,
                     'source_command': command, 'source_file': str(source.relative_to(ROOT)), 'date': '2026-12-18',
                     'used_in': ENTRY + '；AI辅助审核；' + pointer + '; quality_certified=false', 'status': status})
        provenance.append({'metric': rows[-1]['metric'], 'source_file': rows[-1]['source_file'],
                           'source_sha256': sha(source), 'source_pointer': pointer, 'value': value})

    for r in report['rounds']:
        source = OUT / r['round'] / 'summary.json'
        for category, g in [('overall', r['metrics']['overall']), *r['metrics']['by_category'].items()]:
            base = '/metrics/overall' if category == 'overall' else '/metrics/by_category/' + category
            for key in ['total', 'ok', 'executable_rate', 'correct', 'correctness_denominator', 'result_accuracy']:
                add(r['round'] + '_' + category + '_' + key, g[key], source, base + '/' + key,
                    'ratio' if 'rate' in key or 'accuracy' in key else 'questions')
            for state, value in g['status_counts'].items():
                add(r['round'] + '_' + category + '_status_' + state, value, source, base + '/status_counts/' + state)
        for key, value in r['tokens'].items():
            add(r['round'] + '_' + key, value, source, '/tokens/' + key, 'tokens')
        for key in ['actual_API_requests', 'known_public_rate_subtotal_CNY', 'unknown_usage_calls', 'vendor_invoice_CNY']:
            add(r['round'] + '_' + key, r['budget'][key], source, '/budget/' + key,
                'CNY' if key.endswith('CNY') else 'requests',
                'observed-token-public-rate-estimate-not-vendor-invoice' if 'public_rate' in key else 'measured-ai-assisted-not-certified')
    source = OUT / 'repeat_summary.json'
    for metric, values in report['descriptive_statistics_complete_rounds'].items():
        for key, value in values.items():
            add(metric + '_' + key, value, source, '/descriptive_statistics_complete_rounds/' + metric + '/' + key,
                'ratio' if 'rate' in metric or 'accuracy' in metric else 'questions')
    for key in ['planned_rounds', 'started_rounds', 'completed_rounds', 'executed_questions', 'range_covers_both_001_002_ok',
                'OQ_R4_002_remains_open', 'quality_certified', 'plan_acceptance_claimed', 'test_executions', 'R5_question_executions']:
        add(key, report[key], source, '/' + key)
    for key, value in report['budget'].items():
        if isinstance(value, dict):
            continue
        status = 'observed-token-public-rate-estimate-not-vendor-invoice' if 'public_rate' in key else 'measured-ai-assisted-not-certified'
        if any(s in key for s in ['planning', 'reserve', 'reservation']):
            status = 'planning-reserve-not-spend-not-vendor-invoice'
        if 'cap' in key or 'stop' in key or 'maximum' in key:
            status = 'user-authorized-existing-budget-gate'
        add('budget_' + key, value, source, '/budget/' + key, 'CNY' if key.endswith('CNY') else 'count_or_flag', status)
    assert len({r['metric'] for r in rows}) == len(rows)
    return rows, provenance


def finalize():
    guard = read(OUT / 'repeat_guard.json')
    report = read(OUT / 'repeat_summary.json')
    if (OUT / 'ledger_provenance.json').exists():
        raise FileExistsError('finalization already recorded; never append twice')
    detail = ROOT / 'outputs/thesis/numbers_detail.csv'
    assert sha(detail) == guard['prior_detail_sha256'] and csv_rows(detail) == guard['prior_detail_rows']
    assert sha(ROOT / 'outputs/thesis/numbers.csv') == guard['protected_sha256']['outputs/thesis/numbers.csv']
    rows, provenance = build_ledger_rows()
    assert not {r['metric'] for r in rows} & {r['metric'] for r in guard['prior_detail_rows']}
    before = detail.read_bytes()
    assert before.endswith(b'\n')
    import io
    buffer = io.StringIO(newline='')
    writer = csv.DictWriter(buffer, fieldnames=list(guard['prior_detail_rows'][0]), lineterminator='\n')
    writer.writerows(rows)
    detail.write_bytes(before + buffer.getvalue().encode())
    write(OUT / 'ledger_provenance.json', {'detail_added': len(rows), 'main_changed': 0, 'historical_detail_changes': 0,
                                          'before_sha256': guard['prior_detail_sha256'], 'after_sha256': sha(detail), 'rows': provenance})
    stats = report['descriptive_statistics_complete_rounds']
    ok, correct = stats['ok'], stats['correct']
    b = report['budget']
    round_text = '；'.join(f"{r['round']} ok={r['metrics']['overall']['ok']}/29、correct={r['metrics']['overall']['correct']}/26" for r in report['rounds'])
    disclosure = (f"完整轮{report['completed_rounds']}/5，执行题次{report['executed_questions']}/145；{round_text}。"
                  f"ok计数均值={ok['mean']}、样本SD={ok['sample_SD']}、范围={ok['min']}–{ok['max']}；"
                  f"correct计数均值={correct['mean']}、样本SD={correct['sample_SD']}、范围={correct['min']}–{correct['max']}。"
                  f"{report['conclusion']}。仅n=5描述性统计，不能证明根因，OQ-R4-002未撤。")
    register = ROOT / DOCS[2]
    assert register.read_text() == guard['prior_docs'][DOCS[2]]
    register.write_text(register.read_text() + f'''

## AI-R4-004 — C1固定配置dev29五轮重复采样诊断（2026-12-18）

结论：采纳全部预注册重复采样证据；保留每轮结果及失败并写理由；排除择优轮次、根因认证和泛化性能认证。review_method=AI辅助审核，review_entry=AI-R4-004；不是人工标注。

方法：N=5、固定dev29原题序，生产qwen4-max、temperature=0.0、disable_thinking=true、max_output_tokens=4096、max_repairs=1，与AI-R4-003 C1完全同配置。SYSTEM_PROMPT sha256=339b69ea300d34fd3d90e2d478b15c43603aecd483e2410283f32c944f312f28；生产代码/提示词/评分器/题库/gold/图谱均未改。冻结文件先于首次API；每题至多2逻辑attempt，内部默认JSON重试不增加attempt数；每轮87/本轮435请求硬门，逐请求保留真实usage、延迟、round/item_id及连续编号。轮间不看结果调整、不早停择轮、不补跑；机理3题不进正确率分母；无test/R5执行、无模板回退。

实测：{disclosure}

费用：API={b['actual_API_requests']}，未知usage={b['unknown_usage_calls']}，公开价估计¥{b['known_public_rate_subtotal_CNY']:.7f}，未知预留¥{b['unknown_usage_reserve_CNY']:.7f}，vendor_invoice_CNY=unknown。历史750为规划预留、前三轮R4估计5.57753另计；本轮后全局规划¥{b['global_planning_total_CNY']:.7f}，R4累计规划¥{b['combined_R4_planning_CNY']:.7f}；均非真实账单认证。stop_reason={report['stop_reason']}。

口径：报告每轮ok/29、correct/26及5轮均值±样本SD（ddof=1）、min–max；仅描述性统计，不做显著性检验，不挑最好轮作为最终数字。与001/002/003全部单轮并列，001同时保留原10/26及新口径11/26，不回改旧评分。若论文引用R4 dev测度，使用五轮均值±SD和逐轮明细；quality_certified=false、plan_acceptance_claimed=false。

产物：outputs/eval/r4/repeat-20261218/下repeat_guard.json、text2cypher_execution_freeze.json、round-01..05/、repeat_summary.{{json,md}}、budget_live.json、ledger_provenance.json、verification.{{json,log}}、verify_repeat.py、make_test.log、ruff.log、project_ruff.log。新增runner=scripts/eval_text2cypher_dev_repeat.py；运行命令为/opt/anaconda3/envs/sib-rag-py311/bin/python scripts/eval_text2cypher_dev_repeat.py execute（已执行，一次性封存，勿重跑）；只读复核命令为/opt/anaconda3/envs/sib-rag-py311/bin/python outputs/eval/r4/repeat-20261218/verify_repeat.py。numbers_detail.csv仅追加、numbers.csv不变。

旧验证器披露：本轮新目录出现前以verify_fix2.verify()只读运行通过，记录verify_fix2_before_repeat.json。旧验证器还固定整个R4路径集合、精确账本末尾及旧状态行，因此新目录/授权追加后其原断言不再适用；verify_repeat原样运行并记录该失败，再以旧产物SHA、旧账本前缀及C1代码/提示词原SHA独立复核。未改旧verifier或快照，也未重写旧verification文件。完成即停，待决项21，不进入批次6。
''')
    oq = ROOT / DOCS[3]
    assert oq.read_text() == guard['prior_docs'][DOCS[3]]
    oq.write_text(oq.read_text() + f'''

处理结果追加（2026-12-18，AI-R4-004）：保留原值并写理由。C1固定配置五轮重复采样的观察结果为：{disclosure}
范围对照只依预注册口径如实记录，不把波动归因于任何单一因素；没有改变prompt、契约或评分。依据：outputs/eval/r4/repeat-20261218/repeat_summary.{{json,md}}及各round-XX/summary.json、questions/、usage/。本条未撤，剩余待决21；完成即停，不进入批次6。
''')
    for name in DOCS[:2]:
        p = ROOT / name
        assert p.read_text() == guard['prior_docs'][name]
        lines = p.read_text().splitlines(keepends=True)
        lines[1] = '日期：2026-12-18\n'
        lines[2] = '当前批次：5（诊断）（AI-R4-004 C1固定配置dev29五轮重复采样；完成即停）\n'
        lines[3] = '剩余待决项数：21（OQ-R4-002未撤；只报波动范围，不进入批次6）\n'
        p.write_text(''.join(lines))
    print(f'repeat_ledger: detail_added={len(rows)}; main_changed=0; historical_detail_changes=0; register=AI-R4-004; pending=21; batch6_started=false')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'execute', 'finalize'])
    args = parser.parse_args()
    logging.getLogger('neo4j.notifications').setLevel(logging.ERROR)
    if args.action == 'prepare':
        prepare()
    elif args.action == 'execute':
        return asyncio.run(execute())
    else:
        finalize()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
