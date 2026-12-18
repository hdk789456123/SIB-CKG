"""Execute the authorized frozen R5 groups once, with durable usage and budget gates."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OLD = ROOT / 'outputs/eval/r5/batch2-20261215'
DEFAULT_BATCH = ROOT / 'outputs/eval/r5/batch2-20261216'


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    temporary.replace(path)


def append(path, value):
    with Path(path).open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + '\n')
        handle.flush()
        os.fsync(handle.fileno())


def estimate_call(call, prices):
    """Keep missing usage unknown; use an explicit public-rate upper scenario for budgeting."""
    rate = prices.get(call.get('model'))
    if rate is None:
        return {'known_CNY': None, 'reserve_CNY': None, 'rate_missing': True}
    inputs, outputs = call.get('input_tokens'), call.get('output_tokens')
    if 'tiers' in rate:
        tier = next((t for t in rate['tiers'] if type(inputs) is int and inputs <= t['input_max']), rate['tiers'][-1])
        input_rate, output_rate = tier['input'], tier['output_upper']
        mode = 'thinking_mode_unknown_conservative_output_rate'
    elif 'busy_input' in rate:
        hour = datetime.fromtimestamp(call.get('finished_unix', time.time()), ZoneInfo('Asia/Shanghai')).hour
        band = 'idle' if hour >= 22 or hour < 8 else 'busy'
        input_rate, output_rate = rate[band + '_input'], rate[band + '_output']
        mode = band
    else:
        input_rate, output_rate, mode = rate['input'], rate['output'], 'frozen_public_rate'
    known = type(inputs) is int and type(outputs) is int
    return {
        'known_CNY': (inputs * input_rate + outputs * output_rate) / 1e6 if known else None,
        'reserve_CNY': 0 if known else rate.get('context_ceiling', 1_000_000) * max(
            rate.get('input', 0), rate.get('busy_input', 0), input_rate,
        ) / 1e6 + 8192 * output_rate / 1e6,
        'input_rate': input_rate, 'output_rate': output_rate, 'rate_mode': mode,
        'vendor_invoice_CNY': None,
    }


def budget_snapshot(batch):
    execution = read(batch / 'execution_protocol.json')
    prices = read(batch / 'prices.json')['models']
    calls, known, reserve, unknown, finished = 0, 0.0, 0.0, 0, 0
    group_means = []
    for task in execution['tasks']:
        directory = batch / 'runs' / task['key']
        traces = sorted((directory / 'traces').glob('*.json'))
        finished += len(traces)
        group_cost, group_unknown = 0.0, False
        for path in sorted((directory / 'model_usage').glob('q*/*.json')):
            call = read(path)
            calls += 1
            estimate = estimate_call(call, prices)
            if estimate['known_CNY'] is None:
                unknown += 1
                group_unknown = True
                reserve += estimate['reserve_CNY'] if estimate['reserve_CNY'] is not None else 139
            else:
                known += estimate['known_CNY']
                group_cost += estimate['known_CNY']
        if traces and not group_unknown:
            group_means.append(group_cost / len(traces))
    per_remaining = max([execution['calibration_per_question_CNY'], *group_means])
    remaining = max(0, execution['planned_executions']['total'] - finished)
    return {
        'model_calls': calls, 'completed_questions': finished, 'remaining_questions': remaining,
        'known_public_rate_subtotal_CNY': known,
        'public_rate_cost_CNY': known if unknown == 0 else None,
        'unknown_usage_calls': unknown, 'unknown_call_ceiling_reserve_CNY': reserve,
        'projection_per_remaining_question_CNY': per_remaining,
        'projected_total_CNY': known + reserve + remaining * per_remaining,
        'budget_cap_CNY': execution['budget_cap_CNY'], 'vendor_invoice_CNY': None,
        'projection_is_planning_scenario_not_invoice': True,
    }


def verify_protected(batch):
    protected = read(batch / 'protected_inputs.json')
    changed = [name for name, digest in protected.items() if sha(ROOT / name) != digest]
    if changed:
        raise ValueError('protected inputs changed: ' + ', '.join(changed))
    return len(protected)


def prepare(batch):
    target = batch / 'execution_protocol.json'
    if target.exists():
        raise FileExistsError('formal execution is already frozen')
    verify_protected(batch)
    gate = read(batch / 'preflight/entity_27687/checks.json')
    assert gate['status'] == 'passed' and len(gate['checks']) == 13
    assert gate['model_api_calls'] == gate['generation_construction_attempts'] == 0
    assert not gate['blocked_network_attempts']
    prior = read(OLD / 'execution_protocol_v3.json')
    tasks = []
    for item in [*prior['main_comparisons'], prior['dev_reference'], *prior['dev_variants']]:
        task = dict(item)
        group = 'main' if item['group'] == 'main' else ('dev_reference' if item['group'] == 'paired_reference' else 'dev')
        task.update(key=f'{group}_{item["name"]}', generation_authorized=True,
                    neo4j_port=27687 if item['name'] == 'no_entity_linking' else (17687 if item['name'] == 'regex_data' else 7687))
        tasks.append(task)
        assert sha(ROOT / item['benchmark']) == item['benchmark_sha256']
    assert sum(t['items'] for t in tasks) == 646 and len(tasks) == 14
    earlier = []
    for path in (ROOT / 'outputs/eval/r5').rglob('run_manifest.json'):
        manifest = read(path)
        if manifest.get('split') == 'test' and manifest.get('run_with_model_calls') and manifest.get('selected_items', 0):
            earlier.append(str(path.relative_to(ROOT)))
    assert not earlier, 'test has earlier executions; do not rerun: ' + str(earlier)
    policy = {
        'schema': 'r5_authorized_execution_20261216',
        'authorization': 'User authorized batch 2 items 3/4; scoped 27687 exception for no_entity_linking approved in chat.',
        'source_design': str((OLD / 'execution_protocol_v3.json').relative_to(ROOT)),
        'source_design_sha256': sha(OLD / 'execution_protocol_v3.json'),
        'full_run_authorized': True, 'tasks': tasks,
        **{k: prior[k] for k in ('planned_executions', 'sensitivity_scopes', 'mechanism', 'statistics', 'planned_tables', 'error_analysis_minimum', 'budget_cap_CNY')},
        'protocol_files_sha256': {str(p.relative_to(ROOT)): sha(p) for p in sorted((batch / 'protocols').glob('*.json'))},
        'preflight_sha256': sha(batch / 'preflight/entity_27687/checks.json'),
        'R5_new_test_run_count_before_freeze': 0, 'prior_test_execution_manifests': earlier,
        'frozen_question_changes': 0, 'rubric_changes': 0, 'historical_R2_test_runs': 0,
        'calibration_per_question_CNY': 0.1455, 'vendor_invoice_CNY': None,
        'global_budget_cap_CNY': 800, 'historical_vendor_billed_total_CNY': None,
        'transport_defaults': {'max_tokens': 8192, 'timeout': 180, 'stream_usage': True, 'max_retries': 0},
        'component_limits': {'planner': 1500, 'independent_judge': 1200, 'query_rewrite': 256, 'text2cypher': 4096},
        'historical_s2': 'native frozen workflow and prompts preserved; transport defaults only',
        'quality_scoring': 'shared deterministic bound scorer; mechanism qualitative only',
        'retry_policy': 'one execution per group/item; failed items retained, never retried',
        'budget_policy': 'after each completed group stop if projected total >139; unknown usage has explicit reserve and never equals zero',
        'ai_review_entry': 'AI-R5-008', 'gpu_training': False,
    }
    prices = read(OLD / 'cost_pilot_10/prices.json')
    prices['models']['qwen-plus'] = {
        'source': 'https://help.aliyun.com/zh/model-studio/qwen-plus', 'retrieved_date': '2026-12-16',
        'context_ceiling': 1_000_000,
        'tiers': [
            {'input_max': 128000, 'input': .8, 'output_lower': 2, 'output_upper': 8},
            {'input_max': 256000, 'input': 2.4, 'output_lower': 20, 'output_upper': 24},
            {'input_max': 1000000, 'input': 4.8, 'output_lower': 48, 'output_upper': 64},
        ],
        'budget_uses': 'higher thinking output rate when request mode is unspecified; not invoice',
    }
    write(batch / 'prices.json', prices)
    policy['prices_sha256'] = sha(batch / 'prices.json')
    write(target, policy)
    audit_files = {str(p.relative_to(ROOT)): [p.stat().st_size, p.stat().st_mtime_ns]
                   for p in (ROOT / 'outputs/audit').rglob('*') if p.is_file()}
    audit_dirs = sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'outputs/audit').rglob('*') if p.is_dir())
    code = {str(p.relative_to(ROOT)): sha(p) for p in (ROOT / 'backend').rglob('*.py')}
    write(batch / 'execution_inputs.json', {
        'audit_files': audit_files, 'audit_dirs': audit_dirs, 'implementation_sha256': code,
        'execution_protocol_sha256': sha(target), 'runner_sha256': sha(__file__),
    })
    print('formal_freeze=646; main=475; dev_variants=152; dev_reference=19; R5_new_test_run_count_before_freeze=0', flush=True)


def worker(batch, key):
    execution = read(batch / 'execution_protocol.json')
    task = next(t for t in execution['tasks'] if t['key'] == key)
    destination = batch / 'runs' / key
    assert not destination.exists(), 'group must never be repeated'
    verify_protected(batch)
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false',
                      OMP_NUM_THREADS='4', MKL_NUM_THREADS='4', PYTHONDONTWRITEBYTECODE='1')
    from langchain_core.callbacks import BaseCallbackHandler

    from backend.infrastructure.ai import chat_models
    from backend.infrastructure.eval import qa_runner
    from backend.infrastructure.eval.usage_io import UsageEventStore
    from scripts import run_controlled_qa, run_historical_qa, run_simple_baselines

    class Responses(BaseCallbackHandler):
        raise_error = True
        count = 0

        def on_llm_end(self, response, **kwargs):
            self.count += 1
            folder = destination / 'model_responses'
            folder.mkdir(exist_ok=True)
            write(folder / f'{self.count:05d}.json', {
                'generations': [[{'text': g.text, 'generation_info': g.generation_info}
                                 for g in group] for group in response.generations],
                'llm_output': response.llm_output,
            })

    recorder = Responses()
    original_model = chat_models.init_chat_model

    def bounded_model(*args, **kwargs):
        for name, value in execution['transport_defaults'].items():
            kwargs.setdefault(name, value)
        kwargs['callbacks'] = [*kwargs.get('callbacks', []), recorder]
        return original_model(*args, **kwargs)

    chat_models.init_chat_model = bounded_model
    prices = read(batch / 'prices.json')['models']

    class ObservedUsageStore(UsageEventStore):
        def __call__(self, question, position, call):
            super().__call__(question, position, call)
            if call['status'] != 'started':
                append(batch / 'per_call_live.jsonl', {
                    'group': key, 'question_position': question, 'call_position': position,
                    **call, 'price_estimate': estimate_call(call, prices),
                })

    for module in (run_controlled_qa, run_historical_qa, run_simple_baselines):
        module.UsageEventStore = ObservedUsageStore
    # Historical runner imports UsageEventStore inside its main function too.
    import backend.infrastructure.eval.usage_io as usage_module

    usage_module.UsageEventStore = ObservedUsageStore
    original_run = qa_runner.run_benchmark

    def observed_run(items, system):
        class ProgressSystem:
            name = system.name
            position = 0

            def answer(self, question):
                self.position += 1
                started = time.monotonic()
                result, error = None, None
                try:
                    result = system.answer(question)
                    return result
                except Exception as exc:
                    error = f'{type(exc).__name__}: {str(exc)[:200]}'
                    raise
                finally:
                    append(destination / 'answer_checkpoints.jsonl', {
                        'item_id': items[self.position - 1].id, 'position': self.position,
                        'answer': result.text if result is not None else '',
                        'cited_papers': result.cited_papers if result is not None else [],
                        'cost_tokens': result.cost_tokens if result is not None else None,
                        'error': error, 'latency_s': time.monotonic() - started,
                    })
                    snapshot = budget_snapshot(batch)
                    write(batch / 'budget_live.json', snapshot)
                    print(json.dumps({'group': key, 'finished': self.position, 'items': len(items),
                                      'item_id': items[self.position - 1].id,
                                      'known_CNY': round(snapshot['known_public_rate_subtotal_CNY'], 6),
                                      'projected_CNY': round(snapshot['projected_total_CNY'], 4),
                                      'unknown_usage': snapshot['unknown_usage_calls']}, ensure_ascii=False), flush=True)

        return original_run(items, ProgressSystem())

    for module in (run_controlled_qa, run_historical_qa, run_simple_baselines):
        module.run_benchmark = observed_run
    auth = dict(line.split('=', 1) for line in (ROOT / 'outputs/audit/20261215-neo4j-live/local-auth.env').read_text().splitlines() if '=' in line)
    user, password = auth['NEO4J_AUTH'].split('/', 1)
    os.environ.update(NEO4J_USER=user, NEO4J_PASSWORD=password,
                      NEO4J_URI=f'bolt://127.0.0.1:{task["neo4j_port"]}')
    runner = {'simple': run_simple_baselines.main, 'historical': run_historical_qa.main,
              'workflow': run_controlled_qa.main}[task['kind']]
    arguments = ['--protocol', str(batch / 'protocols' / task['protocol']),
                 '--out-dir', str(destination), '--benchmark', str(ROOT / task['benchmark']),
                 '--benchmark-review', str(ROOT / task['review']), '--split', task['split'],
                 '--qualitative-mechanism', '--run-with-model-calls']
    if task['option']:
        arguments += [task['option'], task['name']]
    return runner(arguments)


def execute(batch):
    execution = read(batch / 'execution_protocol.json')
    lock = batch / 'formal_started.json'
    if lock.exists():
        raise FileExistsError('formal execution already started; inspect live process and never repeat groups')
    verify_protected(batch)
    gate = read(batch / 'preflight/entity_27687/checks.json')
    assert gate['status'] == 'passed' and not gate['blocked_network_attempts']
    write(lock, {'pid': os.getpid(), 'started_unix': time.time(), 'test_run_sequence': 1})
    (batch / 'runs').mkdir(exist_ok=False)
    state = {'status': 'running', 'groups': [], 'planned_questions': 646, 'model_bill_CNY': None}
    try:
        for task in execution['tasks']:
            verify_protected(batch)
            print(f'group_start={task["key"]}; items={task["items"]}; split={task["split"]}', flush=True)
            with (batch / f'{task["key"]}.log').open('wb') as log:
                process = subprocess.Popen([sys.executable, '-u', __file__, '--batch-dir', str(batch), '--worker', task['key']], stdout=log, stderr=subprocess.STDOUT)
                state['current_group'] = task['key']
                state['worker_pid'] = process.pid
                write(batch / 'formal_status.json', state)
                code = process.wait()
            directory = batch / 'runs' / task['key']
            manifest = read(directory / 'run_manifest.json') if (directory / 'run_manifest.json').is_file() else {}
            group = {'group': task['key'], 'exit_code': code, 'status': manifest.get('status', 'worker_failed_before_manifest')}
            state['groups'].append(group)
            snapshot = budget_snapshot(batch)
            write(batch / 'budget_live.json', snapshot)
            print(json.dumps({**group, 'budget': snapshot}, ensure_ascii=False), flush=True)
            if code or group['status'] not in {'completed', 'completed_with_operational_errors'}:
                state.update(status='stopped_execution_failure', stop_group=task['key'])
                break
            if snapshot['projected_total_CNY'] > execution['budget_cap_CNY']:
                state.update(status='stopped_budget_projection', stop_group=task['key'])
                break
        else:
            state['status'] = 'completed'
        return 0 if state['status'] == 'completed' else 2
    finally:
        state['finished_unix'] = time.time()
        state['budget'] = budget_snapshot(batch)
        write(batch / 'formal_status.json', state)
        print(json.dumps({'formal_status': state['status'], 'groups': len(state['groups']),
                          **state['budget']}, ensure_ascii=False), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-dir', type=Path, default=DEFAULT_BATCH)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--execute', action='store_true')
    mode.add_argument('--worker')
    args = parser.parse_args(argv)
    batch = args.batch_dir.resolve()
    if batch.is_relative_to(ROOT / 'outputs/audit'):
        raise ValueError('audit writes are forbidden')
    if args.prepare:
        prepare(batch)
        return 0
    return worker(batch, args.worker) if args.worker else execute(batch)


if __name__ == '__main__':
    raise SystemExit(main())
