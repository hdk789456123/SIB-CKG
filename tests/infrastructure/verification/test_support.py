from __future__ import annotations

from langchain_core.documents import Document

from backend.domain.trust import TrustReport
from backend.infrastructure.verification import keyword_support_report


def test_keyword_support_report_returns_keyword_mode_trust_report() -> None:
    report = keyword_support_report(
        answer="Sodium-ion cathodes improve cycle life and safety.",
        documents=[
            Document(
                page_content="Sodium-ion cathodes improve cycle life and safety in lab tests.",
                metadata={"source_name": "paper-a"},
            )
        ],
    )

    assert isinstance(report, TrustReport)
    assert report.answer_supported is True
    assert report.judge_mode == "keyword"
    assert report.unique_sources == 1
    assert report.confidence == report.evidence_overlap


def test_keyword_support_report_returns_unsupported_when_overlap_is_weak() -> None:
    report = keyword_support_report(
        answer="Large language models need reinforcement learning from human feedback.",
        documents=[Document(page_content="Graph neural networks model molecule structures.")],
    )

    assert report.answer_supported is False
    assert "Evidence is weak" in report.recommendation
    assert report.judge_mode == "keyword"


def test_keyword_support_report_returns_friendly_unsupported_when_no_documents() -> None:
    report = keyword_support_report(
        answer="Any answer text.",
        documents=[],
    )

    assert report.answer_supported is False
    assert report.evidence_overlap == 0.0
    assert report.unique_sources == 0
    assert "No evidence retrieved" in report.recommendation
