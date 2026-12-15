from __future__ import annotations

import json

import pytest

from backend.infrastructure.eval.ai_review import REQUIRED_CHECKS
from backend.infrastructure.ingestion.retrieval_corpus import file_sha
from scripts.run_controlled_qa import check_review


def save(path, data):
    path.write_text(json.dumps(data))


@pytest.fixture
def reviewed(tmp_path):
    benchmark = tmp_path / "benchmark.jsonl"
    benchmark.write_text('{"id":"A","split":"dev"}\n{"id":"B","split":"test"}\n')
    source = tmp_path / "source.txt"
    source.write_text("Synthetic source used only to verify the declaration contract.")
    register = tmp_path / "register.md"
    register.write_text("AI-QA-SYNTHETIC: unit-test declarations only.")
    audit = tmp_path / "audit.json"
    audit_data = {
        "schema": "qa_benchmark_ai_assisted_audit_v1",
        "review_method": "ai_assisted",
        "benchmark_sha256": file_sha(benchmark),
        "items": [
            {
                "id": identity,
                "decision": "approved",
                "rationale": "Synthetic review declaration; no scientific result.",
                "checks": dict.fromkeys(REQUIRED_CHECKS, True),
                "sources": [{"path": str(source), "sha256": file_sha(source), "locator": "line 1"}],
            }
            for identity in ("A", "B")
        ],
    }
    save(audit, audit_data)
    review = tmp_path / "review.json"
    review_data = {
        "schema": "qa_benchmark_ai_assisted_review_v1",
        "review_method": "ai_assisted",
        "human_review_completed": False,
        "benchmark_sha256": file_sha(benchmark),
        "reviewer": "AI fixture, not human signoff",
        "review_models": ["synthetic-model"],
        "reviewed_at": "2000-01-01T00:00:00+00:00",
        "review_register": {"path": str(register), "entry_id": "AI-QA-SYNTHETIC"},
        "audit": {"path": str(audit), "sha256": file_sha(audit)},
    }
    save(review, review_data)
    return benchmark, review, audit, source, register, review_data, audit_data


def test_ai_declaration_is_disclosed_and_binds_all_items_and_sources(reviewed):
    benchmark, review, audit, source, register, _, _ = reviewed
    result = check_review(review, benchmark)
    assert result["review_method"] == "ai_assisted"
    assert result["human_review_declaration_supplied"] is False
    assert result["ai_review_declaration_supplied"] is True
    assert result["reviewed_items"] == 2
    assert result["review_semantics_independently_certified"] is False
    assert result["bound_review_files_sha256"] == {str(audit): file_sha(audit), str(source): file_sha(source)}
    register.write_text(register.read_text() + "\nA second review is now listed.\n")
    assert check_review(review, benchmark) == result


@pytest.mark.parametrize("mutation", ["human_claim", "method", "models", "unregistered", "wrong_benchmark", "future", "audit_drift", "source_drift"])
def test_invalid_ai_review_or_provenance_cannot_authorize_execution(reviewed, mutation):
    benchmark, review, audit, source, _, declaration, _ = reviewed
    if mutation == "human_claim":
        declaration["human_review_completed"] = True
    elif mutation == "method":
        declaration["review_method"] = "human"
    elif mutation == "models":
        declaration["review_models"] = []
    elif mutation == "unregistered":
        declaration["review_register"]["entry_id"] = "not-in-register"
    elif mutation == "wrong_benchmark":
        declaration["benchmark_sha256"] = "0" * 64
    elif mutation == "future":
        declaration["reviewed_at"] = "2999-01-01T00:00:00+00:00"
    elif mutation == "audit_drift":
        audit.write_text(audit.read_text() + "\n")
    else:
        source.write_text("Changed evidence after the review.")
    save(review, declaration)
    with pytest.raises(ValueError):
        check_review(review, benchmark)


@pytest.mark.parametrize("mutation", ["missing_item", "duplicate_item", "unknown_item", "unresolved", "unchecked", "numeric_truthy", "no_reason", "no_sources", "no_locator"])
def test_ai_audit_requires_complete_source_bound_approval(reviewed, mutation):
    benchmark, review, audit, _, _, declaration, audit_data = reviewed
    first = audit_data["items"][0]
    if mutation == "missing_item":
        audit_data["items"].pop()
    elif mutation == "duplicate_item":
        audit_data["items"][1]["id"] = "A"
    elif mutation == "unknown_item":
        audit_data["items"][1]["id"] = "C"
    elif mutation == "unresolved":
        first["decision"] = "needs_review"
    elif mutation == "unchecked":
        first["checks"]["source_support"] = False
    elif mutation == "numeric_truthy":
        first["checks"]["source_support"] = 1
    elif mutation == "no_reason":
        first["rationale"] = " "
    elif mutation == "no_sources":
        first["sources"] = []
    else:
        first["sources"][0]["locator"] = ""
    save(audit, audit_data)
    declaration["audit"]["sha256"] = file_sha(audit)
    save(review, declaration)
    with pytest.raises(ValueError):
        check_review(review, benchmark)


def test_all_three_controlled_clis_share_the_same_review_gate():
    from scripts import run_controlled_qa, run_historical_qa, run_simple_baselines

    assert run_historical_qa.check_review is run_controlled_qa.check_review
    assert run_simple_baselines.check_review is run_controlled_qa.check_review


def test_ai_audit_rechecks_unchanged_item_id_with_modified_benchmark_content(reviewed):
    benchmark, review, _, _, _, _, _ = reviewed
    benchmark.write_text('{"id":"A","question":"a different question"}\n{"id":"B"}\n')
    with pytest.raises(ValueError):
        check_review(review, benchmark)
