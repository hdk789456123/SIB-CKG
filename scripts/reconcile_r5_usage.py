"""Reconcile saved R5 telemetry without invoking models or changing frozen execution.

The HTTP fixture is synthetic. It demonstrates a recorder defect, never recovers
real tokens. Optional connectivity probes send DNS/TCP/TLS traffic only, no HTTP.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import inspect
import json
import os
import socket
import ssl
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import resume_r5_formal as resume
from scripts.run_r5_formal import estimate_call, read, sha, write


def local_time(value):
    return datetime.fromtimestamp(value, ZoneInfo('Asia/Shanghai')).isoformat()


def structured_fixture():
    """Exercise the installed SDK/recorder with an invalid, wholly synthetic plan."""
    import httpx
    from langchain_openai import ChatOpenAI

    from backend.infrastructure.ai.model_usage import (
        capture_model_usage,
        invoke_structured_observed,
    )
    from backend.infrastructure.research.planning import PlanSchema

    mock_requests = []

    def respond(request):
        mock_requests.append(request.method)
        return httpx.Response(200, request=request, json={
            'id': 'offline-fixture', 'object': 'chat.completion', 'created': 0,
            'model': 'offline-fixture',
            'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {
                'role': 'assistant', 'content': json.dumps({'sub_tasks': ['x' * 81]}),
            }}],
            'usage': {'prompt_tokens': 17, 'completion_tokens': 23, 'total_tokens': 40},
        })

    with (
        patch('socket.socket', side_effect=AssertionError('offline fixture forbids sockets')),
        patch('socket.create_connection', side_effect=AssertionError('offline fixture forbids sockets')),
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
    ):
        model = ChatOpenAI(model='offline-fixture', api_key='offline-fixture',
                           base_url='https://offline.invalid/v1', http_client=client,
                           max_retries=0)
        with capture_model_usage() as ledger:
            try:
                invoke_structured_observed(model, PlanSchema, ['offline fixture'], component='planner')
            except Exception as error:
                assert type(error).__name__ == 'ValidationError'
                response = getattr(error, 'response', None)
                assert response is not None
                body = response.json()
                assert body['usage']['total_tokens'] == 40
                assert ledger.calls[-1]['total_tokens'] is None
                assert len(mock_requests) == 1
                source = Path(inspect.getsourcefile(ChatOpenAI._generate))
                return {
                    'synthetic_only': True, 'error_type': type(error).__name__,
                    'exception_has_http_response': True,
                    'synthetic_http_response_total_tokens': 40,
                    'current_recorder_total_tokens': None,
                    'mock_transport_requests': len(mock_requests),
                    'real_model_api_calls': 0, 'real_usage_recovered': 0,
                    'installed_sdk_source': str(source), 'installed_sdk_sha256': sha(source),
                    'recorder_sha256': sha(ROOT / 'backend/infrastructure/ai/model_usage.py'),
                    'limitation': 'No original response body exists for the 19 validation failures; '
                                  'the fixture cannot prove their bodies contained usage.',
                }
    raise AssertionError('invalid synthetic plan unexpectedly accepted')


def reconcile(batch):
    """Bind each missing usage row to its immutable call file, not estimated tokens."""
    protected = resume.verify_frozen(batch)
    budget = resume.verify_authorization(batch)
    execution = read(batch / 'execution_protocol.json')
    tasks = {t['key']: t for t in execution['tasks']}
    prices = read(batch / 'prices.json')['models']
    with (batch / 'per_call.csv').open(encoding='utf-8-sig', newline='') as handle:
        calls = list(csv.DictReader(handle))
    assert len(calls) == budget['model_calls']
    unknown, inventory, verified_artifacts = [], [], 0
    for group in read(batch / 'formal_status.json')['groups']:
        key = group['group']
        directory = batch / 'runs' / key
        manifest = read(directory / 'run_manifest.json')
        for name, digest in manifest['artifacts_sha256'].items():
            assert sha(directory / name) == digest, name
            verified_artifacts += 1
        raw_paths = sorted((directory / 'model_responses').glob('*.json'))
        raw_times = [(p.stat().st_mtime_ns / 1e9, p) for p in raw_paths]
        group_calls = [c for c in calls if c['group'] == key]
        missing = [c for c in group_calls if not c['total_tokens']]
        inventory.append({'group': key, 'calls': len(group_calls),
                          'known_usage_calls': len(group_calls) - len(missing),
                          'saved_callback_responses': len(raw_paths)})
        items = [json.loads(line) for line in (ROOT / tasks[key]['benchmark']).read_text().splitlines()]
        for row in missing:
            path = ROOT / row['source_file']
            call = read(path)
            assert all(call.get(field) is None for field in ('input_tokens', 'output_tokens', 'total_tokens'))
            position = int(path.parent.name[1:])
            assert items[position - 1]['id'] == row['item_id']
            start, end = call['started_unix'], call['finished_unix']
            matching = [str(p.relative_to(ROOT)) for stamp, p in raw_times if start <= stamp <= end]
            # Callback files do not carry request IDs; time overlap is only a candidate.
            assert not matching, 'inspect overlapping callback manually; do not infer usage'
            estimate = estimate_call(call, prices)
            chain = call.get('error_chain_types', [])
            cause = ('name_resolution_error' if chain and chain[-1] == 'gaierror'
                     else 'sdk_structured_validation_error')
            assert cause != 'sdk_structured_validation_error' or call['error_type'] == 'ValidationError'
            unknown.append({
                'call_key': f'{key}/{path.parent.name}/{path.stem}', 'group': key,
                'item_id': row['item_id'], 'component': call['component'], 'model': call['model'],
                'started_unix': start, 'finished_unix': end,
                'started_Asia_Shanghai': local_time(start), 'finished_Asia_Shanghai': local_time(end),
                'elapsed_s': round(end - start, 6), 'error_chain': ' -> '.join(chain),
                'cause': cause, 'input_tokens': 'unknown', 'output_tokens': 'unknown',
                'total_tokens': 'unknown', 'vendor_invoice_CNY': 'unknown',
                'frozen_reserve_CNY': estimate['reserve_CNY'],
                'saved_callback_candidates_by_time': len(matching), 'supplier_request_id': 'not_saved',
                'locally_recovered_real_usage': False,
                'messages_sha256': call['messages_sha256'],
                'source_file': row['source_file'], 'source_file_sha256': sha(path),
                'disposition': '保留原值',
                'reason': '缺失原始usage或账单，保留unknown与冻结预留，不推断为0',
            })
    assert len(unknown) == budget['unknown_usage_calls']
    assert abs(sum(r['frozen_reserve_CNY'] for r in unknown) - budget['unknown_call_ceiling_reserve_CNY']) < 1e-8
    return unknown, {
        'schema': 'r5_free_usage_reconciliation_v1', 'created_Asia_Shanghai': local_time(time.time()),
        'ai_review': 'AI辅助审核', 'registration': 'AI-R5-008', 'budget': budget,
        'unknown_calls': len(unknown), 'unknown_cause_counts': dict(Counter(r['cause'] for r in unknown)),
        'saved_response_inventory': inventory, 'real_usage_recovered': 0,
        'original_response_bodies_for_unknown_calls': 0,
        'response_search_method': 'Saved on_llm_end callback mtimes inside each call interval; '
                                  'these callbacks lack request IDs and cannot prove vendor billing.',
        'protected_files_unchanged': protected, 'verified_run_artifacts': verified_artifacts,
        'frozen_implementation_changes': 0, 'model_api_calls': 0, 'score_changes': 0,
        'test_reruns': 0, 'vendor_invoice_CNY': None,
        'recorder_finding': 'The installed SDK attaches http_response to a validation exception; '
                            'the frozen recorder only reads exception.completion.',
        'network_finding': '50 historical chains terminate in gaierror; this identifies name '
                           'resolution failure at the client, not the responsible DNS/router/vendor.',
        'disposition': '保留原值',
        'reason': 'No auditable real usage recovered; keep unknown usage and the CNY180 stop.',
    }


def connectivity_samples(attempts):
    """Read current DNS and TLS only; no credentials or HTTP payloads are transmitted."""
    from backend.config.settings import AppSettings

    endpoint = urlsplit(AppSettings().openai_base_url)
    assert endpoint.scheme == 'https' and endpoint.hostname
    expected = '2c8ceabdcc05c527b3ee16206b207f50705ea5806d1958142fa449b652df311b'
    assert hashlib.sha256(endpoint.hostname.encode()).hexdigest() == expected
    resolvers = subprocess.run(['scutil', '--dns'], capture_output=True, text=True, check=True).stdout
    nameservers = sorted({line.split(':', 1)[1].strip() for line in resolvers.splitlines()
                          if 'nameserver[' in line})
    rows = []
    for i in range(attempts):
        stamp, started = time.time(), time.monotonic()
        try:
            addresses = socket.getaddrinfo(endpoint.hostname, endpoint.port or 443, type=socket.SOCK_STREAM)
            with (
                socket.create_connection((endpoint.hostname, endpoint.port or 443), timeout=3) as sock,
                ssl.create_default_context().wrap_socket(sock, server_hostname=endpoint.hostname) as tls,
            ):
                row = {'attempt': i + 1, 'status': 'passed', 'addresses': len(addresses), 'tls': tls.version()}
        except OSError as error:
            row = {'attempt': i + 1, 'status': 'failed', 'error_type': type(error).__name__}
        rows.append({**row, 'at_Asia_Shanghai': local_time(stamp),
                     'elapsed_s': round(time.monotonic() - started, 4)})
        if i + 1 < attempts:
            time.sleep(1)
    direct_dns = []
    for resolver in nameservers:
        result = subprocess.run(['dig', '@' + resolver, endpoint.hostname, 'A', '+time=2', '+tries=1'],
                                capture_output=True, text=True, timeout=5, check=False)
        direct_dns.append({'resolver': resolver, 'returncode': result.returncode,
                           'stdout_redacted': result.stdout.replace(endpoint.hostname, '<frozen-model-host>'),
                           'stderr_redacted': result.stderr.replace(endpoint.hostname, '<frozen-model-host>')})
    return {'endpoint_hostname_sha256': expected, 'attempts': rows, 'direct_dns': direct_dns,
            'passed': sum(r['status'] == 'passed' for r in rows), 'attempt_count': attempts,
            'model_api_calls': 0, 'http_requests': 0, 'system_configuration_changes': 0,
            'historical_root_cause_proven': False,
            'interpretation': 'A bounded present-time observation does not establish historical availability '
                              'or demonstrate that the intermittent failure is fixed.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-dir', type=Path, default=ROOT / 'outputs/eval/r5/batch2-20261216')
    parser.add_argument('--probe-dns', action='store_true')
    args = parser.parse_args()
    batch = args.batch_dir.resolve()
    assert batch == ROOT / 'outputs/eval/r5/batch2-20261216', 'only the existing batch is writable'
    targets = [batch / 'unknown_usage_reconciliation.csv', batch / 'usage_reconciliation.json']
    assert not any(p.exists() for p in targets), 'keep the first diagnosis; do not overwrite it'
    os.environ.update(LANGCHAIN_TRACING_V2='false', LANGSMITH_TRACING='false', HF_HUB_OFFLINE='1')
    rows, report = reconcile(batch)
    report['offline_fixture'] = structured_fixture()
    if args.probe_dns:
        report['connectivity'] = connectivity_samples(12)
    report['script_sha256'] = sha(Path(__file__))
    # Repeat the immutable-input guard after all free diagnostics.
    assert resume.verify_frozen(batch) == report['protected_files_unchanged']
    resume.verify_authorization(batch)
    with targets[0].open('x', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    report['reconciliation_csv_sha256'] = sha(targets[0])
    write(targets[1], report)
    causes = report['unknown_cause_counts']
    print(f"unknown_calls={len(rows)}; DNS={causes['name_resolution_error']}; validation={causes['sdk_structured_validation_error']}; recovered_real_usage=0")
    print('offline_fixture_response_tokens=40; recorder_total_tokens=None; mock_requests=1; real_model_API_calls=0')
    if args.probe_dns:
        dns = report['connectivity']
        print(f"current_DNS_TLS={dns['passed']}/{dns['attempt_count']}; HTTP_requests=0; historical_root_cause_proven=False")
    print(f"protected_sha_ok={report['protected_files_unchanged']}; run_artifacts_sha_ok={report['verified_run_artifacts']}; frozen_changes=0; test_reruns=0")
    print(f"budget_cap_CNY={report['budget']['budget_cap_CNY']}; projected_CNY={report['budget']['projected_total_CNY']:.7f}; vendor_invoice=unknown; remaining_unrun=171")


if __name__ == '__main__':
    main()
