"""Execute only untouched R5 dev groups under the user's CNY300 total cap."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import resume_r5_formal as previous
from scripts import run_r5_formal as original

AUTHORIZATION = 'dev_authorization_300_20261217.json'
INPUTS = 'dev_resume_inputs_20261217.json'
PREFLIGHT = 'dev_resume_preflight_20261217.json'
STARTED = 'dev_resume_started_20261217.json'
PREVIOUS_STATUS = 'pre_dev_resume_status_20261217.json'
BASE_BUDGET_SNAPSHOT = original.budget_snapshot


def effective_budget(batch):
    """Only the cap changes; all observed costs and unknown reserves remain."""
    authorization = original.read(batch / AUTHORIZATION)
    if authorization['authorized_budget_cap_CNY'] != 300 or authorization['global_budget_cap_CNY'] != 800:
        raise ValueError('budget differs from the CNY300 user confirmation')
    snapshot = BASE_BUDGET_SNAPSHOT(batch)
    return {**snapshot, 'original_budget_cap_CNY': snapshot['budget_cap_CNY'],
            'previous_authorized_cap_CNY': 180, 'budget_cap_CNY': 300,
            'budget_authorization_sha256': original.sha(batch / AUTHORIZATION)}


def check_budget(snapshot):
    if snapshot['projected_total_CNY'] > snapshot['budget_cap_CNY']:
        raise ValueError('projected total exceeds the authorized CNY300 cap')


def dev_tasks(execution, state, batch):
    pending = previous.remaining_tasks(execution, state, batch)
    if any(t['split'] != 'dev' or t['items'] != 19 for t in pending):
        raise ValueError('this authorization covers untouched dev groups only')
    return pending


def verify_authorization(batch):
    previous.verify_authorization(batch)
    inputs = original.read(batch / INPUTS)
    checks = {batch / AUTHORIZATION: inputs['authorization_sha256'],
              Path(__file__): inputs['resume_runner_sha256'],
              batch / PREVIOUS_STATUS: inputs['previous_status_sha256']}
    checks.update({ROOT / p: h for p, h in inputs['completed_group_files_sha256'].items()})
    if any(original.sha(p) != h for p, h in checks.items()):
        raise ValueError('dev authorization or completed 475 executions changed')
    return effective_budget(batch)


def prepare(batch):
    if any((batch / name).exists() for name in (AUTHORIZATION, INPUTS, PREVIOUS_STATUS)):
        raise FileExistsError('dev continuation already frozen')
    previous.verify_frozen(batch)
    previous.verify_authorization(batch)
    state = original.read(batch / 'formal_status.json')
    if state['status'] != 'stopped_budget_projection' or len(state['groups']) != 5:
        raise ValueError('expected the frozen five-group budget stop')
    pending = dev_tasks(original.read(batch / 'execution_protocol.json'), state, batch)
    if len(pending) != 9 or sum(t['items'] for t in pending) != 171:
        raise ValueError('confirmation covers precisely nine groups and 171 dev executions')
    files = {}
    for group in state['groups']:
        directory = batch / 'runs' / group['group']
        manifest = original.read(directory / 'run_manifest.json')
        for name, digest in manifest['artifacts_sha256'].items():
            if original.sha(directory / name) != digest:
                raise ValueError('completed group artifact hash mismatch')
        files.update({str(p.relative_to(ROOT)): original.sha(p)
                      for p in directory.rglob('*') if p.is_file()})
    authorization = {
        'schema': 'r5_user_dev_budget_amendment_20261217',
        'user_confirmation': '批准本批总上限 ¥300，继续剩余 171 题次',
        'authorized_budget_cap_CNY': 300, 'previous_authorized_cap_CNY': 180,
        'original_budget_cap_CNY': 139, 'global_budget_cap_CNY': 800,
        'prior_completed_question_executions': 475,
        'remaining_question_executions': 171, 'remaining_tasks': [t['key'] for t in pending],
        'unknown_usage_is_zero': False, 'test_reruns': 0, 'gpu_training': False,
        'frozen_scoring_changed': False,
        'execution_protocol_sha256': original.sha(batch / 'execution_protocol.json'),
        'budget_policy': 'Keep the original estimator and unknown reserves; check before each group '
                         'and stop after a completed group if projected total exceeds300.',
    }
    original.write(batch / AUTHORIZATION, authorization)
    original.write(batch / PREVIOUS_STATUS, state)
    original.write(batch / INPUTS, {
        'authorization_sha256': original.sha(batch / AUTHORIZATION),
        'resume_runner_sha256': original.sha(__file__),
        'previous_status_sha256': original.sha(batch / PREVIOUS_STATUS),
        'completed_group_files_sha256': files,
    })
    check_budget(effective_budget(batch))
    print(f'dev_authorized_cap_CNY=300; previous_executions=475; remaining_executions=171; previous_group_files={len(files)}; frozen_protocol_changes=0')


def preflight(batch):
    target = batch / PREFLIGHT
    if target.exists():
        raise FileExistsError('keep the recorded free preflight immutable')
    count = previous.verify_frozen(batch)
    check_budget(verify_authorization(batch))
    report = {'status': 'running', 'connectivity': previous.connectivity(), 'graphs': [],
              'model_api_calls': 0, 'http_requests': 0, 'graph_writes': 0,
              'protected_files_unchanged': count}
    original.write(target, report)
    if report['connectivity']['status'] != 'passed':
        report['status'] = 'failed'
        original.write(target, report)
        print(json.dumps(report, ensure_ascii=False), flush=True)
        return 2
    from backend.infrastructure.eval.controlled_resources import verify_database
    from backend.infrastructure.graph.kg_store import Neo4jGraphStore

    auth = dict(line.split('=', 1) for line in (ROOT / 'outputs/audit/20261215-neo4j-live/local-auth.env').read_text().splitlines() if '=' in line)
    user, password = auth['NEO4J_AUTH'].split('/', 1)
    try:
        for filename, port in [('common.json', 7687), ('regex.json', 17687), ('unlinked.json', 27687)]:
            protocol = original.read(batch / 'protocols' / filename)
            reader = Neo4jGraphStore(f'bolt://127.0.0.1:{port}', user, password)
            try:
                result = verify_database(reader, Path(protocol['graph_nodes']['path']), Path(protocol['graph_edges']['path']))
            finally:
                reader.close()
            report['graphs'].append({'protocol': filename, 'port': port, **result})
        report['status'] = 'passed'
    except Exception as error:
        report.update(status='failed', error_type=type(error).__name__, failure=str(error)[:160])
    original.write(target, report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report['status'] == 'passed' else 2


def worker(batch, key):
    verify_authorization(batch)
    state = original.read(batch / 'formal_status.json')
    allowed = dev_tasks(original.read(batch / 'execution_protocol.json'), state, batch)
    if key not in {t['key'] for t in allowed}:
        raise ValueError('worker is outside the remaining dev scope')
    original.budget_snapshot = effective_budget
    return original.worker(batch, key)


def execute(batch):
    if (batch / STARTED).exists():
        raise FileExistsError('dev continuation already started; never repeat a group')
    previous.verify_frozen(batch)
    check_budget(verify_authorization(batch))
    gate = original.read(batch / PREFLIGHT)
    if gate['status'] != 'passed' or gate['model_api_calls'] or gate['http_requests'] or gate['graph_writes']:
        raise ValueError('free connectivity/graph preflight did not pass')
    state = original.read(batch / 'formal_status.json')
    pending = dev_tasks(original.read(batch / 'execution_protocol.json'), state, batch)
    with (batch / STARTED).open('x') as handle:
        json.dump({'pid': os.getpid(), 'started_unix': time.time(),
                   'remaining_question_executions': sum(t['items'] for t in pending),
                   'authorization_sha256': original.sha(batch / AUTHORIZATION),
                   'preflight_sha256': original.sha(batch / PREFLIGHT)}, handle)
    state.update(status='running', continuation_authorization=AUTHORIZATION)
    state.pop('finished_unix', None)
    state.pop('stop_group', None)
    original.write(batch / 'formal_status.json', state)
    try:
        for task in pending:
            previous.verify_frozen(batch)
            check_budget(verify_authorization(batch))
            connection = previous.connectivity()
            original.write(batch / f'dev_resume_connectivity_{task["key"]}.json', connection)
            if connection['status'] != 'passed':
                state.update(status='stopped_connectivity_failure', stop_group=task['key'])
                break
            print(f'group_start={task["key"]}; items={task["items"]}; split=dev; cap_CNY=300', flush=True)
            with (batch / f'{task["key"]}.log').open('xb') as log:
                process = subprocess.Popen([sys.executable, '-u', __file__, '--batch-dir', str(batch), '--worker', task['key']], stdout=log, stderr=subprocess.STDOUT)
                state.update(current_group=task['key'], worker_pid=process.pid)
                original.write(batch / 'formal_status.json', state)
                code = process.wait()
            path = batch / 'runs' / task['key'] / 'run_manifest.json'
            manifest = original.read(path) if path.is_file() else {}
            group = {'group': task['key'], 'exit_code': code, 'status': manifest.get('status', 'worker_failed_before_manifest')}
            state['groups'].append(group)
            snapshot = effective_budget(batch)
            original.write(batch / 'budget_live.json', snapshot)
            print(json.dumps({**group, 'budget': snapshot}, ensure_ascii=False), flush=True)
            if code or group['status'] not in {'completed', 'completed_with_operational_errors'}:
                state.update(status='stopped_execution_failure', stop_group=task['key'])
                break
            if snapshot['projected_total_CNY'] > snapshot['budget_cap_CNY']:
                state.update(status='stopped_budget_projection', stop_group=task['key'])
                break
        else:
            state['status'] = 'completed'
    except BaseException as error:
        state.update(status='stopped_controller_failure', error_type=type(error).__name__)
        raise
    finally:
        state.update(finished_unix=time.time(), budget=effective_budget(batch))
        original.write(batch / 'formal_status.json', state)
        print(json.dumps({'formal_status': state['status'], 'groups': len(state['groups']), **state['budget']}, ensure_ascii=False), flush=True)
    return 0 if state['status'] == 'completed' else 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-dir', type=Path, default=original.DEFAULT_BATCH)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--preflight', action='store_true')
    mode.add_argument('--execute', action='store_true')
    mode.add_argument('--worker')
    args = parser.parse_args(argv)
    batch = args.batch_dir.resolve()
    if not batch.is_relative_to(ROOT) or batch.is_relative_to(ROOT / 'outputs/audit'):
        raise ValueError('continuation must stay in the authorized project batch, never audit')
    if args.prepare:
        prepare(batch)
        return 0
    if args.preflight:
        return preflight(batch)
    return worker(batch, args.worker) if args.worker else execute(batch)


if __name__ == '__main__':
    raise SystemExit(main())
