"""Continue only untouched R5 groups under the user's recorded CNY180 amendment."""
from __future__ import annotations

import argparse
import json
import os
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import run_r5_formal as original  # noqa: E402

AUTHORIZATION = 'resume_authorization_20261217.json'
INPUTS = 'resume_inputs_20261217.json'
PREFLIGHT = 'resume_preflight_20261217.json'
STARTED = 'resume_started_20261217.json'
BASE_BUDGET_SNAPSHOT = original.budget_snapshot


def remaining_tasks(execution, state, batch):
    """A completed prefix is immutable; a partial or unexpected directory is never retried."""
    tasks, groups = execution['tasks'], state['groups']
    if len(groups) > len(tasks):
        raise ValueError('more completed groups than frozen tasks')
    for task, group in zip(tasks, groups, strict=False):
        if group['group'] != task['key'] or group['exit_code'] != 0 or group['status'] not in {
            'completed', 'completed_with_operational_errors',
        }:
            raise ValueError('state is not a successful frozen prefix')
        if not (batch / 'runs' / task['key'] / 'run_manifest.json').is_file():
            raise ValueError('completed group has no manifest')
    pending = tasks[len(groups):]
    if any((batch / 'runs' / task['key']).exists() for task in pending):
        raise FileExistsError('a remaining group already has output; never retry it')
    return pending


def effective_budget(batch):
    """Change only the authorized cap; retain original costs, unknowns and reserves."""
    authorization = original.read(batch / AUTHORIZATION)
    if authorization['authorized_budget_cap_CNY'] != 180 or authorization['global_budget_cap_CNY'] != 800:
        raise ValueError('budget differs from the user confirmation')
    snapshot = BASE_BUDGET_SNAPSHOT(batch)
    return {**snapshot, 'original_budget_cap_CNY': snapshot['budget_cap_CNY'],
            'budget_cap_CNY': authorization['authorized_budget_cap_CNY'],
            'budget_authorization_sha256': original.sha(batch / AUTHORIZATION)}


def check_budget(snapshot):
    if snapshot['projected_total_CNY'] > snapshot['budget_cap_CNY']:
        raise ValueError('projected total exceeds the authorized CNY180 cap')


def verify_frozen(batch):
    count = original.verify_protected(batch)
    execution = original.read(batch / 'execution_protocol.json')
    initial = original.read(batch / 'execution_inputs.json')
    checks = {batch / 'execution_protocol.json': initial['execution_protocol_sha256'],
              ROOT / 'scripts/run_r5_formal.py': initial['runner_sha256'],
              batch / 'prices.json': execution['prices_sha256']}
    checks.update({ROOT / p: h for p, h in initial['implementation_sha256'].items()})
    checks.update({ROOT / p: h for p, h in execution['protocol_files_sha256'].items()})
    if any(original.sha(p) != h for p, h in checks.items()):
        raise ValueError('frozen implementation/protocol changed')
    audit = {str(p.relative_to(ROOT)): [p.stat().st_size, p.stat().st_mtime_ns]
             for p in (ROOT / 'outputs/audit').rglob('*') if p.is_file()}
    directories = sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'outputs/audit').rglob('*') if p.is_dir())
    if audit != initial['audit_files'] or directories != initial['audit_dirs']:
        raise ValueError('read-only audit tree changed')
    return count


def verify_authorization(batch):
    inputs = original.read(batch / INPUTS)
    checks = {batch / AUTHORIZATION: inputs['authorization_sha256'],
              Path(__file__): inputs['resume_runner_sha256'],
              batch / 'pre_resume_status_20261217.json': inputs['previous_status_sha256']}
    checks.update({ROOT / p: h for p, h in inputs['completed_group_files_sha256'].items()})
    if any(original.sha(p) != h for p, h in checks.items()):
        raise ValueError('authorization or previously completed group changed')
    return effective_budget(batch)


def prepare(batch):
    if (batch / AUTHORIZATION).exists() or (batch / INPUTS).exists():
        raise FileExistsError('continuation already frozen')
    verify_frozen(batch)
    state = original.read(batch / 'formal_status.json')
    if state['status'] != 'stopped_budget_projection':
        raise ValueError('only the documented budget stop may be resumed')
    execution = original.read(batch / 'execution_protocol.json')
    pending = remaining_tasks(execution, state, batch)
    if sum(t['items'] for t in pending) != 266 or len(state['groups']) != 4:
        raise ValueError('confirmation covers precisely the remaining 266 executions')
    completed_files = {}
    for group in state['groups']:
        directory = batch / 'runs' / group['group']
        manifest = original.read(directory / 'run_manifest.json')
        for name, digest in manifest['artifacts_sha256'].items():
            path = directory / name
            if original.sha(path) != digest:
                raise ValueError('original group artifact hash mismatch')
        for path in directory.rglob('*'):
            if path.is_file():
                completed_files[str(path.relative_to(ROOT))] = original.sha(path)
    authorization = {
        'schema': 'r5_user_budget_amendment_20261217',
        'user_confirmation': '我确认',
        'confirmed_proposal': '本批总上限从139元改为180元；免费连通性检查通过后仅续未运行266题；不重跑380题；全局800元不变。',
        'original_budget_cap_CNY': 139, 'authorized_budget_cap_CNY': 180,
        'global_budget_cap_CNY': 800, 'unknown_usage_is_zero': False,
        'prior_completed_question_executions': 380,
        'remaining_tasks': [t['key'] for t in pending],
        'remaining_question_executions': 266,
        'execution_protocol_sha256': original.sha(batch / 'execution_protocol.json'),
        'budget_policy': 'Original estimate and unknown reserves; stop at a completed-group boundary if projected total exceeds180.',
        'frozen_scoring_changed': False, 'gpu_training': False,
    }
    original.write(batch / AUTHORIZATION, authorization)
    original.write(batch / 'pre_resume_status_20261217.json', state)
    original.write(batch / INPUTS, {
        'authorization_sha256': original.sha(batch / AUTHORIZATION),
        'resume_runner_sha256': original.sha(__file__),
        'previous_status_sha256': original.sha(batch / 'pre_resume_status_20261217.json'),
        'completed_group_files_sha256': completed_files,
    })
    check_budget(effective_budget(batch))
    print('resume_authorized_cap_CNY=180; previous_executions=380; remaining_executions=266; frozen_protocol_changes=0')


def connectivity():
    """DNS, TCP and TLS only: no HTTP request, generation object, or API call."""
    from backend.config.settings import AppSettings

    url = urlsplit(AppSettings().openai_base_url or '')
    if url.scheme != 'https' or not url.hostname:
        raise ValueError('expected the frozen HTTPS model endpoint')
    port = url.port or 443
    rows = []
    for attempt in range(1, 4):
        started = time.monotonic()
        try:
            addresses = socket.getaddrinfo(url.hostname, port, type=socket.SOCK_STREAM)
            with (
                socket.create_connection((url.hostname, port), timeout=15) as sock,
                ssl.create_default_context().wrap_socket(sock, server_hostname=url.hostname) as tls,
            ):
                rows.append({'attempt': attempt, 'status': 'passed', 'addresses': len(addresses),
                             'tls': tls.version(), 'elapsed_s': round(time.monotonic() - started, 3)})
        except (OSError, ssl.SSLError) as error:
            rows.append({'attempt': attempt, 'status': 'failed', 'error_type': type(error).__name__,
                         'error': str(error)[:160]})
        if attempt < 3:
            time.sleep(1)
    return {'status': 'passed' if all(r['status'] == 'passed' for r in rows) else 'failed',
            'endpoint_hostname_sha256': original.hashlib.sha256(url.hostname.encode()).hexdigest(),
            'attempts': rows, 'model_api_calls': 0, 'http_requests': 0, 'generation_models_constructed': 0}


def preflight(batch):
    target = batch / PREFLIGHT
    if target.exists():
        raise FileExistsError('keep the recorded free preflight immutable')
    count = verify_frozen(batch)
    check_budget(verify_authorization(batch))
    report = {'status': 'running', 'connectivity': connectivity(), 'graphs': [],
              'model_api_calls': 0, 'graph_writes': 0, 'protected_files_unchanged': count}
    original.write(target, report)
    if report['connectivity']['status'] != 'passed':
        report['status'] = 'failed'
        original.write(target, report)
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
    original.budget_snapshot = effective_budget
    return original.worker(batch, key)


def execute(batch):
    if (batch / STARTED).exists():
        raise FileExistsError('continuation already started; never repeat a group')
    verify_frozen(batch)
    check_budget(verify_authorization(batch))
    gate = original.read(batch / PREFLIGHT)
    if gate['status'] != 'passed' or gate['model_api_calls'] != 0 or gate['graph_writes'] != 0:
        raise ValueError('free connectivity/graph preflight did not pass')
    state = original.read(batch / 'formal_status.json')
    pending = remaining_tasks(original.read(batch / 'execution_protocol.json'), state, batch)
    original.write(batch / STARTED, {'pid': os.getpid(), 'started_unix': time.time(),
                                   'remaining_question_executions': sum(t['items'] for t in pending),
                                   'authorization_sha256': original.sha(batch / AUTHORIZATION)})
    state.update(status='running', continuation_authorization=AUTHORIZATION)
    state.pop('finished_unix', None)
    state.pop('stop_group', None)
    original.write(batch / 'formal_status.json', state)
    try:
        for task in pending:
            verify_frozen(batch)
            check_budget(verify_authorization(batch))
            connection = connectivity()
            original.write(batch / f'resume_connectivity_{task["key"]}.json', connection)
            if connection['status'] != 'passed':
                state.update(status='stopped_connectivity_failure', stop_group=task['key'])
                break
            print(f'group_start={task["key"]}; items={task["items"]}; split={task["split"]}; cap_CNY=180', flush=True)
            log_path = batch / f'{task["key"]}.log'
            with log_path.open('xb') as log:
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
        raise ValueError('continuation must use the authorized project batch, never audit')
    if args.prepare:
        prepare(batch)
        return 0
    if args.preflight:
        return preflight(batch)
    return worker(batch, args.worker) if args.worker else execute(batch)


if __name__ == '__main__':
    raise SystemExit(main())
