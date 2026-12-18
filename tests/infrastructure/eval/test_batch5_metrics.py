"""Scoring regressions only; fixtures are never used as experimental evidence."""
from __future__ import annotations

import pytest

from scripts.eval_r2b_retrieval import score_retrieval
from scripts.eval_text2cypher_dev import aggregate, row_matches, score_result, usage_cost
from scripts.score_caption_pairing import review_rows
from scripts.score_text2cypher_execution import corrected_cases, explicit_null_refusal


def test_recall_is_macro_and_missing_ranking_is_zero():
    queries = [{"query_id": "a", "relevant_ids": ["F001"]},
               {"query_id": "b", "relevant_ids": ["F001", "F002", "F003"]}]
    score = score_retrieval(queries, {"a": ["F001"], "b": ["F001"]}, {"F001", "F002", "F003"})
    assert score["macro_recall_at_5"] == pytest.approx((1 + 1 / 3) / 2)
    missing = score_retrieval(queries, {"a": ["F001"]}, {"F001", "F002", "F003"})
    assert missing["macro_recall_at_5"] == .5


@pytest.mark.parametrize("ranking", [{"a": ["F001", "F001"]}, {"a": ["F099"]}, {"z": []}])
def test_invalid_rankings_rejected(ranking):
    with pytest.raises(ValueError):
        score_retrieval([{"query_id": "a", "relevant_ids": ["F001"]}], ranking, {"F001"})


def test_missing_f017_is_still_in_qrel_denominator():
    result = score_retrieval([{"query_id": "q", "relevant_ids": ["F017", "F018"]}],
                             {"q": ["F018"]}, {"F017", "F018"})
    assert result["macro_recall_at_5"] == .5


def reference():
    return {"material": "sample", "property": "specific_capacity", "value": 90,
            "unit": "mAh/g", "conditions": {"c_rate": 1, "temperature_C": 30}}


def row():
    return {"material": "sample", "property": "specific_capacity", "value": 90,
            "unit": "mAh/g", "c_rate": 1, "temperature_C": 30, "cycle_number": None, "paper_id": "P1"}


@pytest.mark.parametrize("key,value", [("c_rate", 2), ("temperature_C", None), ("cycle_number", 50),
                                      ("material", "other"), ("unit", "%"), ("value", 45)])
def test_numeric_record_rejects_wrong_or_missing_conditions(key, value):
    assert row_matches(row(), reference())
    assert not row_matches({**row(), key: value}, reference())


def test_numeric_does_not_oracle_select_correct_row_from_wrong_answer_set():
    item = {"category": "numeric", "expected_papers": ["P1"], "expected_record": reference(), "tolerance": .02}
    assert score_result(item, {"status": "ok", "rows": [row()]})["correct"]
    assert not score_result(item, {"status": "ok", "rows": [row(), {**row(), "value": 45}]})["correct"]


def test_transport_error_is_not_successful_unanswerable():
    item = {"category": "unanswerable"}
    assert score_result(item, {"status": "unanswerable", "rows": []})["correct"]
    assert score_result(item, {"status": "ok", "rows": []})["correct"]
    assert not score_result(item, {"status": "error", "rows": []})["correct"]


def test_paper_alone_is_not_multihop_correctness():
    item = {"category": "multihop", "expected_papers": ["P1"], "source_record_ids": ["g1"]}
    result = {"status": "ok", "rows": [row()]}
    assert not score_result(item, result, source_records={"g1": reference()})["correct"]
    result["rows"][0].update(evidence_id="e1", evidence="verbatim support")
    assert score_result(item, result, source_records={"g1": reference()})["correct"]


def test_comparison_requires_two_source_rows_and_correct_difference():
    item = {"category": "aggregate", "expected_papers": ["P1"], "source_record_ids": ["a", "b"],
            "expected_value": 20, "tolerance": .02, "expected_unit": "mAh/g"}
    second = {**row(), "value": 70}
    records = {"a": reference(), "b": {**reference(), "value": 70}}
    assert score_result(item, {"status": "ok", "rows": [row(), second]}, source_records=records)["correct"]
    assert not score_result(item, {"status": "ok", "rows": [row()]}, source_records=records)["correct"]


def test_unknown_usage_never_becomes_zero_cost():
    result = usage_cost({"input_tokens": None, "output_tokens": None}, .5)
    assert result["public_rate_estimate_CNY"] is None
    assert result["unknown_usage_reserve_CNY"] == .5
    assert result["vendor_invoice_CNY"] is None


def test_executability_and_quality_have_different_denominators():
    result = aggregate([{"category": "numeric", "status": "ok", "score": {"correct": False}},
                        {"category": "mechanism", "status": "unanswerable", "score": {"correct": None}}])
    assert result["overall"]["executable_rate"] == .5
    assert result["overall"]["correctness_denominator"] == 1
    assert result["by_category"]["mechanism"]["result_accuracy"] is None


def test_caption_summary_keeps_all_images_and_ai_disclosure():
    labels = [{"sample_id": "F001", "family": "x"}, {"sample_id": "F002", "family": "x"}]
    rows, report = review_rows(labels, [["F001", "正确", "对应面板"], ["F002", "错误", "不相关图注"]])
    assert report["accuracy"] == .5
    assert report["incorrect"] == 1
    assert report["quality_certified"] is False
    assert all(r["review_method"] == "AI辅助审核" for r in rows)
    with pytest.raises(ValueError):
        review_rows(labels, [["F001", "正确", "对应面板"]])


@pytest.mark.parametrize("content,expected", [('null', False), ('[]', False), ('{}', False),
                                            ('{"cypher": null}', True), ('{"cypher": ""}', False),
                                            ('```json\n{"cypher":null}\n```', True)])
def test_refusal_requires_explicit_null_not_exhausted_parser(content, expected):
    assert explicit_null_refusal({"API_calls": [{"response_text": content}]}) is expected


def test_native_status_preserved_but_malformed_refusal_not_credited():
    native = {"id": "d", "category": "unanswerable", "status": "unanswerable",
              "API_calls": [{"response_text": "[]"}], "score": {"correct": True}}
    cases, changes = corrected_cases([native])
    assert len(changes) == 1
    assert cases[0]["status"] == "unanswerable"
    assert cases[0]["score"]["correct"] is False
    assert native["score"]["correct"] is True
