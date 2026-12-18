"""A budget amendment cannot replay completed or partially executed questions."""
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    'r5_formal_resume', Path(__file__).resolve().parents[3] / 'scripts/resume_r5_formal.py',
)
resume = importlib.util.module_from_spec(spec)
spec.loader.exec_module(resume)


def prefix_fixture(tmp_path):
    execution = {'tasks': [{'key': 's0', 'items': 95}, {'key': 's1', 'items': 95}]}
    state = {'groups': [{'group': 's0', 'exit_code': 0, 'status': 'completed_with_operational_errors'}]}
    directory = tmp_path / 'runs/s0'
    directory.mkdir(parents=True)
    (directory / 'run_manifest.json').write_text('{}')
    return execution, state


def test_resume_preserves_failed_items_in_completed_group(tmp_path):
    execution, state = prefix_fixture(tmp_path)
    assert resume.remaining_tasks(execution, state, tmp_path) == [{'key': 's1', 'items': 95}]


@pytest.mark.parametrize('change', ['order', 'exit_code', 'missing_manifest', 'partial_output'])
def test_resume_rejects_a_nonprefix_or_preexisting_partial_output(tmp_path, change):
    execution, state = prefix_fixture(tmp_path)
    if change == 'order':
        state['groups'][0]['group'] = 's1'
    elif change == 'exit_code':
        state['groups'][0]['exit_code'] = 2
    elif change == 'missing_manifest':
        (tmp_path / 'runs/s0/run_manifest.json').unlink()
    else:
        (tmp_path / 'runs/s1').mkdir()
    with pytest.raises((ValueError, FileExistsError)):
        resume.remaining_tasks(execution, state, tmp_path)


def test_amended_cap_keeps_unknown_cost_and_reserve_unchanged(tmp_path, monkeypatch):
    (tmp_path / resume.AUTHORIZATION).write_text(json.dumps({
        'authorized_budget_cap_CNY': 180, 'global_budget_cap_CNY': 800,
    }))
    original = {'budget_cap_CNY': 139, 'public_rate_cost_CNY': None,
                'unknown_usage_calls': 41, 'unknown_call_ceiling_reserve_CNY': 101.4394624,
                'projected_total_CNY': 159.6418053}
    monkeypatch.setattr(resume, 'BASE_BUDGET_SNAPSHOT', lambda _: dict(original))
    amended = resume.effective_budget(tmp_path)
    assert amended['public_rate_cost_CNY'] is None
    assert amended['unknown_usage_calls'] == 41
    assert amended['unknown_call_ceiling_reserve_CNY'] == original['unknown_call_ceiling_reserve_CNY']
    assert amended['projected_total_CNY'] == original['projected_total_CNY']
    assert amended['budget_cap_CNY'] == 180 and amended['original_budget_cap_CNY'] == 139
    resume.check_budget(amended)
    with pytest.raises(ValueError, match='exceeds'):
        resume.check_budget({**amended, 'projected_total_CNY': 180.01})


def test_existing_continuation_lock_prevents_a_second_execution(tmp_path):
    (tmp_path / resume.STARTED).write_text('{}')
    with pytest.raises(FileExistsError, match='never repeat'):
        resume.execute(tmp_path)


def test_changed_authorization_is_rejected_before_execution(tmp_path, monkeypatch):
    authorization = tmp_path / resume.AUTHORIZATION
    authorization.write_text('{}')
    state = tmp_path / 'pre_resume_status_20261217.json'
    state.write_text('{}')
    (tmp_path / resume.INPUTS).write_text(json.dumps({
        'authorization_sha256': resume.original.sha(authorization),
        'resume_runner_sha256': resume.original.sha(resume.__file__),
        'previous_status_sha256': resume.original.sha(state),
        'completed_group_files_sha256': {},
    }))
    authorization.write_text('{"changed": true}')
    monkeypatch.setattr(resume, 'effective_budget', lambda _: pytest.fail('budget must not run'))
    with pytest.raises(ValueError, match='authorization'):
        resume.verify_authorization(tmp_path)
