"""Budget projection preserves unknown usage and the full remaining execution count."""
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    'r5_formal_budget', Path(__file__).resolve().parents[3] / 'scripts/run_r5_formal.py',
)
formal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(formal)


def test_missing_usage_is_unknown_with_positive_reserve():
    result = formal.estimate_call({'model': 'qwen4-max', 'input_tokens': None,
                                   'output_tokens': None}, {'qwen4-max': {'input': 10, 'output': 30}})
    assert result['known_CNY'] is None
    assert result['reserve_CNY'] > 10
    assert result['vendor_invoice_CNY'] is None


def test_real_usage_uses_input_and_output_rates_separately():
    result = formal.estimate_call({'model': 'qwen4-max', 'input_tokens': 1000,
                                   'output_tokens': 100}, {'qwen4-max': {'input': 10, 'output': 30}})
    assert result['known_CNY'] == pytest.approx(.013)
    assert result['reserve_CNY'] == 0


def test_unverified_price_never_becomes_zero_cost():
    result = formal.estimate_call({'model': 'missing', 'input_tokens': 10,
                                   'output_tokens': 10}, {})
    assert result['known_CNY'] is None and result['reserve_CNY'] is None


def test_projection_keeps_all_646_questions_and_slowest_observed_group_cost(tmp_path):
    (tmp_path / 'execution_protocol.json').write_text(json.dumps({
        'tasks': [{'key': 'main_s4'}], 'calibration_per_question_CNY': .1455,
        'planned_executions': {'total': 646}, 'budget_cap_CNY': 139,
    }))
    (tmp_path / 'prices.json').write_text(json.dumps({'models': {'qwen4-max': {'input': 10, 'output': 30}}}))
    trace = tmp_path / 'runs/main_s4/traces'
    trace.mkdir(parents=True)
    (trace / '0001.json').write_text('{}')
    usage = tmp_path / 'runs/main_s4/model_usage/q0001'
    usage.mkdir(parents=True)
    (usage / 'c0001.json').write_text(json.dumps({
        'model': 'qwen4-max', 'input_tokens': 20000, 'output_tokens': 1000,
    }))
    result = formal.budget_snapshot(tmp_path)
    assert result['completed_questions'] == 1 and result['remaining_questions'] == 645
    assert result['projected_total_CNY'] == pytest.approx(646 * .23)
    assert result['projected_total_CNY'] > 139


def test_pending_call_preserves_unknown_and_reserves_the_call(tmp_path):
    (tmp_path / 'execution_protocol.json').write_text(json.dumps({
        'tasks': [{'key': 'main_s4'}], 'calibration_per_question_CNY': .1455,
        'planned_executions': {'total': 646}, 'budget_cap_CNY': 139,
    }))
    (tmp_path / 'prices.json').write_text(json.dumps({'models': {'qwen4-max': {'input': 10, 'output': 30}}}))
    usage = tmp_path / 'runs/main_s4/model_usage/q0001'
    usage.mkdir(parents=True)
    (usage / 'c0001.json').write_text(json.dumps({'model': 'qwen4-max', 'status': 'started'}))
    result = formal.budget_snapshot(tmp_path)
    assert result['public_rate_cost_CNY'] is None
    assert result['unknown_usage_calls'] == 1
    assert result['unknown_call_ceiling_reserve_CNY'] > 10
    assert result['remaining_questions'] == 646


def test_execution_refuses_existing_start_instead_of_retrying(tmp_path):
    (tmp_path / 'execution_protocol.json').write_text('{}')
    (tmp_path / 'formal_started.json').write_text('{}')
    with pytest.raises(FileExistsError, match='never repeat'):
        formal.execute(tmp_path)
