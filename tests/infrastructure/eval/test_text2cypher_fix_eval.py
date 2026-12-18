"""AI-R4-002 scoring and budget regressions; no experimental model invocation."""
from __future__ import annotations

import pytest

from scripts.eval_text2cypher_dev import norm
from scripts.eval_text2cypher_dev_fix import budget_summary, summarize
from scripts.score_text2cypher_execution_fix import reference_names, score_result


def item():
    return {"category": "numeric", "source_record_ids": ["record-1"], "expected_papers": ["P058"],
            "tolerance": .02, "expected_record": {
                "material": "NVP (γ=0)", "property": "specific_capacity", "value": 95,
                "unit": "mAh/g", "conditions": {"c_rate": 1, "cycle_number": 50}}}


def row():
    return {"material": "NVP", "formula": "Na3V2(PO4)3", "paper_id": "P058", "material_id": "mat:1",
            "property": "specific_capacity", "value": 95, "unit": "mAh/g", "c_rate": 1, "cycle_number": 50}


def test_generic_source_formula_rule_accepts_without_parenthesis_parsing():
    reference = item()
    records = {"record-1": {"gold_formula": "Na3V2(PO4)3"}}
    score = score_result(reference, {"status": "ok", "rows": [row()]}, {}, records)
    assert score["correct"] is True
    assert reference_names(reference, reference["expected_record"], records) == {
        norm("NVP (γ=0)"), norm("Na3V2(PO4)3")}
    assert not score_result(reference, {"status": "ok", "rows": [{**row(), "formula": None}]}, {}, records)["correct"]


def test_other_paper_or_source_formula_cannot_expand_reference_names():
    reference = item()
    records = {"other-record": {"gold_formula": "Na3V2(PO4)3"}}
    assert not score_result(reference, {"status": "ok", "rows": [row()]}, {}, records)["correct"]
    records["record-1"] = {"gold_formula": "Na3V2(PO4)3"}
    assert not score_result(reference, {"status": "ok", "rows": [{**row(), "paper_id": "other"}]}, {}, records)["correct"]


@pytest.mark.parametrize("key,value", [("c_rate", 2), ("cycle_number", None), ("value", 45), ("unit", "%")])
def test_formula_acceptance_does_not_relax_conditions_or_quantity(key, value):
    assert not score_result(item(), {"status": "ok", "rows": [{**row(), key: value}]},
                            {}, {"record-1": {"gold_formula": "Na3V2(PO4)3"}})["correct"]


@pytest.mark.parametrize("status,rows,calls,correct", [
    ("invalid_output", [], [{"response_text": "[]"}], False),
    ("unanswerable", [], [{"response_text": "[]"}], False),
    ("unanswerable", [], [{"response_text": '{"cypher":null}'}], True),
    ("ok", [], [{"response_text": '{"cypher":"MATCH ..."}'}], True),
    ("error", [], [], False), ("rejected", [], [], False),
])
def test_refusal_requires_valid_null_or_successful_empty_read(status, rows, calls, correct):
    result = score_result({"category": "unanswerable"},
                          {"status": status, "rows": rows, "API_calls": calls}, {}, {})
    assert result["correct"] is correct


def test_unknown_calls_reserve_cost_and_prior_r4_is_included():
    calls = [{"status": "failed", "cost": {"public_rate_estimate_CNY": None, "unknown_usage_reserve_CNY": .5}},
             {"status": "returned", "cost": {"public_rate_estimate_CNY": .03, "unknown_usage_reserve_CNY": 0}}]
    budget = budget_summary(calls)
    assert budget["unknown_usage_calls"] == 1
    assert budget["batch_public_rate_total_CNY"] is None
    assert budget["global_planning_total_CNY"] == pytest.approx(750 + 1.68946 + .53)
    assert budget["vendor_invoice_CNY"] is None


def test_all_five_states_reported_and_mechanism_excluded():
    result = summarize([{"category": "mechanism", "status": "unanswerable", "rows": [],
                         "attempts": 1, "score": {"correct": None}},
                        {"category": "unanswerable", "status": "invalid_output", "rows": [],
                         "attempts": 2, "score": {"correct": False}}], [])
    group = result["metrics"]["overall"]
    assert group["status_counts"] == {"ok": 0, "unanswerable": 1, "invalid_output": 1, "rejected": 0, "error": 0}
    assert group["correctness_denominator"] == 1
