from __future__ import annotations

import pytest
from langchain_core.documents import Document

from backend.workflows.research.nodes.answer_retry import classify_retry_failure


def _report(
    *,
    reasoning: str = "",
    confidence: float = 0.9,
    evidence_ids: list[int] | None = None,
    failure_type: str | None = "answer_correctable",
) -> dict:
    return {
        "answer_supported": False,
        "unique_sources": 1,
        "confidence": confidence,
        "judge_mode": "llm_judge",
        "claim_verdicts": [{
            "claim": "NVP delivers 118 mAh/g.", "verdict": "not_supported",
            "evidence_ids": [1] if evidence_ids is None else evidence_ids, "reasoning": reasoning,
            "failure_type": failure_type,
        }],
    }


def _evidence(**metadata) -> list[Document]:
    return [Document(page_content="NVP capacity 118 mAh/g at 1 C.", metadata={"source_name": "P058", **metadata})]


def test_retry_only_for_high_confidence_actionable_judge_failure() -> None:
    decision = classify_retry_failure(
        _report(reasoning="The answer states a value that is absent from the cited quote."), _evidence(),
    )
    assert decision["retry"] is True
    assert decision["failure_type"] == "answer_correctable"


def test_skip_on_keyword_or_unavailable_evaluator() -> None:
    for mode in ("keyword", "unavailable", None):
        report = {**_report(reasoning="The answer is not supported."), "judge_mode": mode}
        decision = classify_retry_failure(report, _evidence())
        assert decision["retry"] is False
        assert decision["failure_type"] == "evaluation_unavailable"


def test_skip_when_evaluator_is_uncertain_or_has_no_specific_claim_verdict() -> None:
    weak = classify_retry_failure(_report(reasoning="unsupported", confidence=0.6), _evidence())
    no_claims = classify_retry_failure({**_report(reasoning="unsupported"), "claim_verdicts": []}, _evidence())
    no_anchor = classify_retry_failure(_report(reasoning="unsupported", evidence_ids=[]), _evidence())
    assert weak["failure_type"] == "evaluator_uncertain" and not weak["retry"]
    assert no_claims["failure_type"] == "no_actionable_claim" and not no_claims["retry"]
    assert no_anchor["failure_type"] == "evidence_insufficient" and not no_anchor["retry"]


def test_skip_when_judge_classifies_topic_or_condition_mismatch() -> None:
    topic = classify_retry_failure(_report(failure_type="topic_mismatch"), _evidence())
    condition = classify_retry_failure(_report(failure_type="condition_mismatch"), _evidence())
    assert topic["failure_type"] == "topic_mismatch" and not topic["retry"]
    assert condition["failure_type"] == "condition_mismatch" and not condition["retry"]


def test_skip_if_claim_points_to_disallowed_or_untraceable_source() -> None:
    for metadata in (
        {"numeric_use_allowed": False}, {"measurement_eligible": False},
        {"grounding_status": "fail"}, {"plausibility": "implausible"},
    ):
        decision = classify_retry_failure(_report(reasoning="The claim is not supported."), _evidence(**metadata))
        assert decision["failure_type"] == "source_disallowed"
        assert decision["retry"] is False
    no_source = [Document(page_content="value", metadata={})]
    assert classify_retry_failure(_report(reasoning="unsupported"), no_source)["failure_type"] == "source_disallowed"


def test_same_source_conflicting_measurements_retry_only_as_explicit_comparison() -> None:
    documents = [
        Document(page_content="NVP gives 118 mAh/g.", metadata={
            "source_name": "P058", "paper_id": "P058", "material": "Na3V2(PO4)3",
            "property": "specific_capacity", "value": 118, "unit": "mAh/g", "conditions": {"c_rate": 1},
        }),
        Document(page_content="NVP gives 105 mAh/g.", metadata={
            "source_name": "P058", "paper_id": "P058", "material": "Na3V2(PO4)3",
            "property": "specific_capacity", "value": 105, "unit": "mAh/g", "conditions": {"c_rate": 5},
        }),
    ]
    report = _report(failure_type="same_source_conflict", evidence_ids=[1])
    decision = classify_retry_failure(report, documents)
    assert decision["retry"] is True
    assert decision["failure_type"] == "same_source_conflict"
    assert len(decision["conflicts"]) == 1
    assert {item["value"] for item in decision["conflicts"][0]["records"]} == {105, 118}
    assert {item["conditions"]["c_rate"] for item in decision["conflicts"][0]["records"]} == {1, 5}


def test_same_source_conflict_includes_all_matching_available_evidence() -> None:
    documents = [
        Document(page_content="NVP gives 118 mAh/g.", metadata={
            "source_name": "P058", "paper_id": "P058", "evidence_id": "E1",
            "material": "Na3V2(PO4)3", "property": "specific_capacity", "value": 118,
            "unit": "mAh/g", "conditions": {"c_rate": 1},
        }),
        Document(page_content="NVP gives 105 mAh/g.", metadata={
            "source_name": "P058", "paper_id": "P058", "evidence_id": "E2",
            "material": "Na3V2(PO4)3", "property": "specific_capacity", "value": 105,
            "unit": "mAh/g", "conditions": {"c_rate": 5},
        }),
    ]
    decision = classify_retry_failure(_report(failure_type="same_source_conflict", evidence_ids=[1]), documents)
    assert decision["retry"] is True
    assert {item["evidence_id"] for item in decision["conflicts"][0]["records"]} == {"E1", "E2"}


def test_same_source_conflict_skips_without_confirmed_conflicting_values() -> None:
    report = _report(failure_type="same_source_conflict")
    decision = classify_retry_failure(report, _evidence())
    assert decision["retry"] is False
    assert decision["failure_type"] == "evaluator_uncertain"
    assert decision["conflicts"] == []


def test_distinct_publications_with_different_values_are_not_reported_as_same_source_conflict() -> None:
    documents = [
        Document(page_content="118", metadata={"source_name": "P058", "paper_id": "P058", "material": "NVP", "property": "capacity", "value": 118}),
        Document(page_content="105", metadata={"source_name": "P059", "paper_id": "P059", "material": "NVP", "property": "capacity", "value": 105}),
    ]
    decision = classify_retry_failure(_report(failure_type="answer_correctable"), documents)
    assert decision["failure_type"] == "answer_correctable"
    assert decision["conflicts"] == []


@pytest.mark.parametrize("failure_type", [None, "new_unrecognized_type", "evaluator_uncertain", "evidence_insufficient"])
def test_missing_or_non_correctable_failure_type_never_retries(failure_type: str | None) -> None:
    decision = classify_retry_failure(_report(failure_type=failure_type), _evidence())
    assert decision["retry"] is False


def test_answer_correctable_requires_explicit_high_confidence_judge_and_evidence_anchor() -> None:
    cases = [
        ({**_report(failure_type="answer_correctable"), "judge_mode": "keyword"}, _evidence()),
        (_report(failure_type="answer_correctable", confidence=0.74), _evidence()),
        (_report(failure_type="answer_correctable", evidence_ids=[]), _evidence()),
        (_report(failure_type="answer_correctable"), [Document(page_content="text", metadata={"source_name": "unknown"})]),
    ]
    for report, documents in cases:
        assert classify_retry_failure(report, documents)["retry"] is False
