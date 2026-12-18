"""The CNY300 amendment changes neither frozen costs nor completed test executions."""
import json

import pytest

from scripts import resume_r5_dev as dev


def fixture_prefix(tmp_path):
    execution = {'tasks': [
        {'key': 'main', 'split': 'test', 'items': 95},
        {'key': 'dev', 'split': 'dev', 'items': 19},
    ]}
    state = {'groups': [{'group': 'main', 'exit_code': 0, 'status': 'completed_with_operational_errors'}]}
    directory = tmp_path / 'runs/main'
    directory.mkdir(parents=True)
    (directory / 'run_manifest.json').write_text('{}')
    return execution, state


def test_dev_continuation_accepts_only_untouched_dev_prefix(tmp_path):
    execution, state = fixture_prefix(tmp_path)
    assert dev.dev_tasks(execution, state, tmp_path) == execution['tasks'][1:]


@pytest.mark.parametrize('change', ['test_split', 'item_count', 'partial_output', 'failed_group'])
def test_dev_continuation_rejects_test_or_preexisting_output(tmp_path, change):
    execution, state = fixture_prefix(tmp_path)
    if change == 'test_split':
        execution['tasks'][1]['split'] = 'test'
    elif change == 'item_count':
        execution['tasks'][1]['items'] = 29
    elif change == 'partial_output':
        (tmp_path / 'runs/dev').mkdir()
    else:
        state['groups'][0]['exit_code'] = 2
    with pytest.raises((ValueError, FileExistsError)):
        dev.dev_tasks(execution, state, tmp_path)


def test_300_cap_preserves_unknown_reserves_and_invoice(tmp_path, monkeypatch):
    (tmp_path / dev.AUTHORIZATION).write_text(json.dumps({
        'authorized_budget_cap_CNY': 300, 'global_budget_cap_CNY': 800,
    }))
    baseline = {'budget_cap_CNY': 139, 'unknown_usage_calls': 69,
                'public_rate_cost_CNY': None, 'vendor_invoice_CNY': None,
                'unknown_call_ceiling_reserve_CNY': 218.6951936,
                'projected_total_CNY': 268.6391619}
    monkeypatch.setattr(dev, 'BASE_BUDGET_SNAPSHOT', lambda _: dict(baseline))
    amended = dev.effective_budget(tmp_path)
    for field in ('unknown_usage_calls', 'public_rate_cost_CNY', 'vendor_invoice_CNY',
                  'unknown_call_ceiling_reserve_CNY', 'projected_total_CNY'):
        assert amended[field] == baseline[field]
    assert amended['budget_cap_CNY'] == 300
    assert amended['previous_authorized_cap_CNY'] == 180
    dev.check_budget(amended)
    with pytest.raises(ValueError, match='exceeds'):
        dev.check_budget({**amended, 'projected_total_CNY': 300.01})


def test_dev_continuation_cannot_reuse_its_start_lock(tmp_path):
    (tmp_path / dev.STARTED).write_text('{}')
    with pytest.raises(FileExistsError, match='never repeat'):
        dev.execute(tmp_path)


def test_dev_authorization_rejects_changed_completed_results(tmp_path, monkeypatch):
    (tmp_path / dev.AUTHORIZATION).write_text('{}')
    (tmp_path / dev.PREVIOUS_STATUS).write_text('{}')
    result = tmp_path / 'completed.json'
    result.write_text('{"correct":false}')
    (tmp_path / dev.INPUTS).write_text(json.dumps({
        'authorization_sha256': dev.original.sha(tmp_path / dev.AUTHORIZATION),
        'resume_runner_sha256': dev.original.sha(dev.__file__),
        'previous_status_sha256': dev.original.sha(tmp_path / dev.PREVIOUS_STATUS),
        'completed_group_files_sha256': {str(result): dev.original.sha(result)},
    }))
    monkeypatch.setattr(dev.previous, 'verify_authorization', lambda _: {})
    result.write_text('{"correct":true}')
    with pytest.raises(ValueError, match='475'):
        dev.verify_authorization(tmp_path)
