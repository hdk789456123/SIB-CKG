from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pytest

from scripts import finish_bound_index_pipeline as cli


@pytest.mark.parametrize('command,expected', [
    ('/python -u scripts/build_bound_hybrid_index.py --out-dir /target/encoding --resume', True),
    ('/python -u scripts/unrelated.py --out-dir /target/encoding', False),
    ('/python -u scripts/build_bound_hybrid_index.py --out-dir /other/encoding', False),
    ('/python -u scripts/build_bound_hybrid_index.py', False),
])
def test_wait_targets_the_observed_process_and_exact_output(monkeypatch, command, expected):
    from pathlib import Path
    monkeypatch.setattr(cli.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=0, stdout=command))
    assert cli.matching_process(123, Path('/target/encoding')) is expected


def test_encoding_completion_requires_both_full_artifacts_and_success_status(tmp_path):
    (tmp_path/'contract.json').write_text(json.dumps({'total_chunks': 3}))
    assert cli.encoding_succeeded(tmp_path) is False
    (tmp_path/'encoding_manifest.json').write_text(json.dumps({'encoding_complete': True, 'total_chunks': 3}))
    (tmp_path/'progress.json').write_text(json.dumps({'status': 'stopped', 'encoded_chunks': 2, 'encoding_complete': False}))
    assert cli.encoding_succeeded(tmp_path) is False
    (tmp_path/'progress.json').write_text(json.dumps({'status': 'encoded_pending_materialization', 'encoded_chunks': 3, 'encoding_complete': True}))
    assert cli.encoding_succeeded(tmp_path) is True


def test_transient_observation_failure_is_not_a_terminal_process(monkeypatch, tmp_path):
    monkeypatch.setattr(cli.subprocess, 'run', lambda *a, **k: SimpleNamespace(returncode=2, stdout=''))
    assert cli.matching_process(123, tmp_path) is None


def test_dead_incomplete_encoder_never_starts_materialization(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, 'ROOT', tmp_path)
    monkeypatch.setattr(cli, 'matching_process', lambda *args: False)
    monkeypatch.setattr(cli.subprocess, 'run', lambda *a, **k: pytest.fail('incomplete encoding must not run child jobs'))
    out = tmp_path/'outputs/pipeline'
    assert cli.main(['--encoder-pid','123','--encoding-dir',str(tmp_path/'encoding'),
        '--index-dir',str(tmp_path/'outputs/index'),'--out-dir',str(out),
        '--progress-doc',str(tmp_path/'docs/progress.md')]) == 2
    assert json.loads((out/'pipeline.json').read_text())['status'] == 'encoding_not_complete'


def test_completion_note_is_idempotent_and_never_claims_qa_quality(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, 'ROOT', tmp_path)
    docs = tmp_path/'docs'
    docs.mkdir()
    paths = [docs/'plan.md',docs/'progress.md']
    for path in paths:
        path.write_text('Existing agreed text.\n')
    index, smoke_dir = tmp_path/'outputs/index', tmp_path/'outputs/smoke'
    index.mkdir(parents=True)
    smoke_dir.mkdir()
    manifest = index/'manifest.json'
    manifest.write_text(json.dumps({'status':'complete','rows':3,'quality_certified':False}))
    smoke = smoke_dir/'smoke.json'
    evidence = {'status':'completed','total_indexed_chunks':3,
        'index_manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest(),
        'network_attempts':[],'qa_evaluated':False,'quality_certified':False,'queries':[{}, {}, {}, {}],
        'model_api_calls':0,'training':False,'device':'cpu','relevance_evaluated':False}
    smoke.write_text(json.dumps(evidence))
    cli.append_completion(paths,index,smoke)
    first = [p.read_text() for p in paths]
    cli.append_completion(paths,index,smoke)
    assert first == [p.read_text() for p in paths]
    assert all(t.startswith('Existing agreed text.\n') and '人工审核/GPU训练仍未授权' in t for t in first)
    evidence['qa_evaluated'] = True
    smoke.write_text(json.dumps(evidence))
    with pytest.raises(ValueError):
        cli.append_completion(paths,index,smoke)
    assert first == [p.read_text() for p in paths]


def test_observation_failure_is_retried_before_deciding_encoder_state(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, 'ROOT', tmp_path)
    observations = iter([None, True, False])
    sleeps = []
    monkeypatch.setattr(cli, 'matching_process', lambda *a: next(observations))
    monkeypatch.setattr(cli.time, 'sleep', lambda seconds: sleeps.append(seconds))
    out = tmp_path/'outputs/pipeline'
    assert cli.main(['--encoder-pid','123','--encoding-dir',str(tmp_path/'encoding'),
        '--index-dir',str(tmp_path/'outputs/index'),'--out-dir',str(out),
        '--progress-doc',str(tmp_path/'docs/progress.md')]) == 2
    assert sleeps == [30, 30]


def test_successful_pipeline_runs_both_children_before_updating_documents(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, 'ROOT', tmp_path)
    monkeypatch.setattr(cli, 'matching_process', lambda *a: False)
    monkeypatch.setattr(cli, 'encoding_succeeded', lambda *a: True)
    doc = tmp_path/'docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md'
    doc.parent.mkdir(parents=True)
    doc.write_text('Original plan.\n')
    progress = tmp_path/'docs/progress.md'
    progress.write_text('Original progress.\n')
    phases = []
    def child(command, **kwargs):
        from pathlib import Path
        if command[1].endswith('materialize_bound_hybrid_index.py'):
            phases.append('materialize')
            target = Path(command[command.index('--out-dir')+1])
            target.mkdir(parents=True)
            (target/'manifest.json').write_text(json.dumps({'status':'complete','rows':3,'quality_certified':False}))
        else:
            phases.append('smoke')
            target = Path(command[command.index('--out-dir')+1])
            target.mkdir(parents=True)
            index = Path(command[command.index('--index-dir')+1])
            (target/'smoke.json').write_text(json.dumps({'status':'completed','total_indexed_chunks':3,
                'index_manifest_sha256':hashlib.sha256((index/'manifest.json').read_bytes()).hexdigest(),
                'network_attempts':[],'qa_evaluated':False,'quality_certified':False,'queries':[{}, {}, {}, {}],
                'model_api_calls':0,'training':False,'device':'cpu','relevance_evaluated':False}))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(cli.subprocess, 'run', child)
    out = tmp_path/'outputs/pipeline'
    assert cli.main(['--encoder-pid','123','--encoding-dir',str(tmp_path/'encoding'),
        '--index-dir',str(tmp_path/'outputs/index'),'--out-dir',str(out),
        '--progress-doc',str(progress)]) == 0
    assert phases == ['materialize','smoke']
    assert '统一双路索引任务自动终态' in doc.read_text() and '统一双路索引任务自动终态' in progress.read_text()
    assert json.loads((out/'pipeline.json').read_text())['plan_and_progress_updated'] is True
