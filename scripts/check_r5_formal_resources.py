"""Check the authorized R5 batch locally with generation and external sockets forbidden."""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-dir', type=Path, required=True)
    parser.add_argument('--complete-entity-27687', action='store_true',
                        help='Complete only the failed entity check after explicit scoped authorization.')
    args = parser.parse_args(argv)
    batch = args.batch_dir.resolve()
    destination = batch / 'preflight'
    if batch.is_relative_to(ROOT / 'outputs/audit'):
        raise ValueError('audit output is forbidden')
    prior = None
    if args.complete_entity_27687:
        prior = json.loads((destination / 'checks.json').read_text())
        if (prior['status'] != 'failed' or prior.get('stopped_at') != 'no_entity_linking'
                or len(prior['checks']) != 13 or prior['blocked_network_attempts']
                or prior['model_api_calls'] or prior['generation_construction_attempts']):
            raise ValueError('expected the preserved 12-pass / entity-failure preflight')
        destination = destination / 'entity_27687'
    if destination.exists():
        raise FileExistsError('resource check requires a new preflight directory')
    binding = json.loads((batch / 'graph_binding.json').read_text())
    if binding.get('status') != 'passed':
        raise ValueError('whole-database projection must pass first')
    destination.mkdir(parents=True)
    report = {
        'status': 'checking', 'checks': [], 'blocked_network_attempts': [],
        'generation_construction_attempts': 0, 'model_api_calls': 0,
        'allowed_socket_endpoints': [['127.0.0.1', 7687], ['127.0.0.1', 17687]],
    }
    if prior is not None:
        report['checks'] = prior['checks'][:-1]
        report['prior_failed_check_preserved'] = True
        report['scoped_user_authorization'] = '127.0.0.1:27687 only for no_entity_linking'
    active_system = None
    connect, connect_ex = socket.socket.connect, socket.socket.connect_ex

    def save():
        (destination / 'checks.json').write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
        )

    def allowed(address):
        return (isinstance(address, tuple) and len(address) >= 2
                and address[0] == '127.0.0.1' and (
                    address[1] in (7687, 17687)
                    or (args.complete_entity_27687 and active_system == 'no_entity_linking'
                        and address[1] == 27687)))

    def guard(original, operation):
        def checked(sock, address):
            if not allowed(address):
                report['blocked_network_attempts'].append({
                    'operation': operation, 'address': str(address),
                })
                raise OSError('socket forbidden during zero-API resource preflight')
            return original(sock, address)
        return checked

    def no_generation(*args, **kwargs):
        report['generation_construction_attempts'] += 1
        raise AssertionError('generation model construction forbidden during preflight')

    socket.socket.connect = guard(connect, 'connect')
    socket.socket.connect_ex = guard(connect_ex, 'connect_ex')
    os.environ.update(
        HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false',
        OMP_NUM_THREADS='4', MKL_NUM_THREADS='4',
    )
    save()
    try:
        from backend.infrastructure.ai import chat_models

        chat_models.ChatModelRegistry.get = no_generation
        chat_models.init_chat_model = no_generation
        from scripts.run_controlled_qa import main as workflow
        from scripts.run_historical_qa import main as historical
        from scripts.run_simple_baselines import main as simple

        auth_path = ROOT / 'outputs/audit/20261215-neo4j-live/local-auth.env'
        auth = dict(line.split('=', 1) for line in auth_path.read_text().splitlines() if '=' in line)
        user, password = auth['NEO4J_AUTH'].split('/', 1)
        os.environ.update(NEO4J_USER=user, NEO4J_PASSWORD=password)
        tasks = [
            ('s0_plan', simple, ['--system', 's0_plan'], 'simple', 7687),
            ('s0_common', simple, ['--system', 's0_common'], 'simple', 7687),
            ('s1', simple, ['--system', 's1'], 'simple', 7687),
            ('s2', historical, [], 's2', 7687),
            *[(name, workflow, ['--recipe', name], 'common', 7687) for name in
              ('s3', 's4', 'no_judge', 'no_rerank', 'no_sparse', 'no_rewrite', 'hyde_on')],
            ('regex_data', workflow, ['--recipe', 'regex_data'], 'regex', 17687),
            ('no_entity_linking', workflow, ['--recipe', 'no_entity_linking'], 'unlinked', 7687),
        ]
        if args.complete_entity_27687:
            tasks = [('no_entity_linking', workflow, ['--recipe', 'no_entity_linking'], 'unlinked', 27687)]
        for name, runner, extra, protocol, port in tasks:
            active_system = name
            os.environ['NEO4J_URI'] = f'bolt://127.0.0.1:{port}'
            target = destination / name
            code = runner([
                '--protocol', str(batch / f'protocols/{protocol}.json'),
                '--out-dir', str(target), *extra,
            ])
            manifest = json.loads((target / 'run_manifest.json').read_text())
            check = {
                'system': name, 'exit_code': code, 'status': manifest['status'],
                'failure_code': manifest.get('failure_code'),
            }
            report['checks'].append(check)
            print(json.dumps(check, ensure_ascii=False), flush=True)
            save()
            if (code or manifest['status'] not in {
                'resources_verified_generation_not_started',
                'local_inputs_verified_generation_not_started',
            } or report['blocked_network_attempts'] or report['generation_construction_attempts']):
                report['status'] = 'failed'
                report['stopped_at'] = name
                return 2
        report['status'] = 'passed'
        return 0
    except BaseException as error:
        report.update(status='failed', error_type=type(error).__name__, failure_code=str(error))
        raise
    finally:
        socket.socket.connect, socket.socket.connect_ex = connect, connect_ex
        save()
        print(json.dumps({
            'status': report['status'], 'checks': len(report['checks']),
            'stopped_at': report.get('stopped_at'),
            'blocked_network_attempts': report['blocked_network_attempts'],
            'generation_construction_attempts': report['generation_construction_attempts'],
            'model_api_calls': report['model_api_calls'],
        }, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    raise SystemExit(main())
