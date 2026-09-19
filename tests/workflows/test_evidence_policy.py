from __future__ import annotations

from langchain_core.documents import Document

from backend.workflows.research.contracts import GraphRAGContext, RetrievedContext
from backend.workflows.research.policies.evidence import (
    AnswerMode,
    EvidencePolicySettings,
    NoEvidencePolicy,
    decide_evidence_policy,
)


def test_local_documents_are_sufficient_without_mcp() -> None:
    decision = decide_evidence_policy(
        retrieved=RetrievedContext(documents=[Document(page_content="evidence")]),
        settings=EvidencePolicySettings(),
        mcp_observations=[],
    )

    assert decision.answer_mode is AnswerMode.LOCAL_GROUNDED
    assert decision.local_evidence_status == "sufficient"
    assert decision.should_run_mcp is False


def test_fictional_material_query_refuses_similar_but_unsupported_local_documents() -> None:
    decision = decide_evidence_policy(
        query="What is the measured reversible capacity of the fictional sodium cathode Na9Unobtainium(PO4)3 at 10 C after 9999 cycles?",
        retrieved=RetrievedContext(
            documents=[
                Document(
                    page_content=(
                        "Na3V2(PO4)3 is a sodium-ion polyanionic cathode with reported "
                        "capacity and cycling performance in local literature."
                    )
                )
            ]
        ),
        settings=EvidencePolicySettings(
            no_evidence_policy=NoEvidencePolicy.EXTERNAL_FALLBACK,
            mcp_enabled=False,
            mcp_pre_answer_enabled=True,
        ),
        mcp_observations=[],
    )

    assert decision.answer_mode is AnswerMode.REFUSE
    assert decision.local_evidence_status == "insufficient"
    assert decision.should_call_llm is False


def test_quoted_nonexistent_title_refuses_when_title_is_absent_from_local_evidence() -> None:
    decision = decide_evidence_policy(
        query='What is the DOI of the non-existent paper "Quantum banana Prussian blue cathodes for sodium-ion teleportation"?',
        retrieved=RetrievedContext(
            documents=[
                Document(
                    page_content=(
                        "Prussian blue analog cathodes for sodium-ion batteries can be "
                        "stabilized by vacancy control and water-content engineering."
                    )
                )
            ]
        ),
        settings=EvidencePolicySettings(
            no_evidence_policy=NoEvidencePolicy.EXTERNAL_FALLBACK,
            mcp_enabled=False,
            mcp_pre_answer_enabled=True,
        ),
        mcp_observations=[],
    )

    assert decision.answer_mode is AnswerMode.REFUSE
    assert decision.local_evidence_status == "insufficient"
    assert decision.should_call_llm is False


def test_current_external_status_query_requests_mcp_when_local_evidence_is_not_temporal() -> None:
    decision = decide_evidence_policy(
        query="What is the current 2026 status of CATL or BYD sodium-ion battery commercialization beyond the papers in this corpus?",
        retrieved=RetrievedContext(
            documents=[
                Document(
                    page_content=(
                        "Sodium-ion battery cathode materials include layered oxides, "
                        "polyanionic compounds and Prussian blue analogues."
                    )
                )
            ]
        ),
        settings=EvidencePolicySettings(
            no_evidence_policy=NoEvidencePolicy.EXTERNAL_FALLBACK,
            mcp_enabled=True,
            mcp_pre_answer_enabled=True,
        ),
        mcp_observations=[],
    )

    assert decision.answer_mode is AnswerMode.REFUSE
    assert decision.local_evidence_status == "insufficient"
    assert decision.should_run_mcp is True
    assert decision.should_call_llm is False


def test_supported_high_risk_local_query_can_still_be_local_grounded() -> None:
    decision = decide_evidence_policy(
        query="Which local source discusses redox-couple modulation in NASICON phosphates?",
        retrieved=RetrievedContext(
            documents=[
                Document(
                    page_content=(
                        "Redox Couple Modulation in NASICON Phosphates toward High-Power "
                        "Sodium-Ion Cathodes reports NASICON phosphate redox chemistry."
                    )
                )
            ]
        ),
        settings=EvidencePolicySettings(
            no_evidence_policy=NoEvidencePolicy.EXTERNAL_FALLBACK,
            mcp_enabled=False,
            mcp_pre_answer_enabled=True,
        ),
        mcp_observations=[],
    )

    assert decision.answer_mode is AnswerMode.LOCAL_GROUNDED
    assert decision.local_evidence_status == "sufficient"


def test_graph_rag_counts_as_local_evidence() -> None:
    decision = decide_evidence_policy(
        retrieved=RetrievedContext(
            graph_rag=GraphRAGContext(
                entities=["Na3V2(PO4)3"],
                community_summaries=[],
                graph_context="",
            )
        ),
        settings=EvidencePolicySettings(),
        mcp_observations=[],
    )

    assert decision.answer_mode is AnswerMode.LOCAL_GROUNDED
    assert decision.local_evidence_status == "sufficient"


def test_external_fallback_requests_mcp_when_local_is_insufficient() -> None:
    decision = decide_evidence_policy(
        retrieved=RetrievedContext(),
        settings=EvidencePolicySettings(
            no_evidence_policy=NoEvidencePolicy.EXTERNAL_FALLBACK,
            mcp_enabled=True,
            mcp_pre_answer_enabled=True,
        ),
        mcp_observations=[],
    )

    assert decision.answer_mode == AnswerMode.REFUSE
    assert decision.local_evidence_status == "insufficient"
    assert decision.external_evidence_status == "skipped"
    assert decision.should_run_mcp is True


def test_external_observations_enable_external_grounded_answer() -> None:
    decision = decide_evidence_policy(
        retrieved=RetrievedContext(),
        settings=EvidencePolicySettings(
            no_evidence_policy=NoEvidencePolicy.EXTERNAL_FALLBACK,
            mcp_enabled=True,
            mcp_pre_answer_enabled=True,
        ),
        mcp_observations=[{"source": "web", "content": "external evidence"}],
    )

    assert decision.answer_mode is AnswerMode.EXTERNAL_GROUNDED
    assert decision.external_evidence_status == "sufficient"
    assert decision.should_run_mcp is False


def test_no_evidence_refuses_when_ungrounded_not_allowed() -> None:
    decision = decide_evidence_policy(
        retrieved=RetrievedContext(),
        settings=EvidencePolicySettings(
            no_evidence_policy=NoEvidencePolicy.REFUSE,
            allow_ungrounded_answer=False,
        ),
        mcp_observations=[],
    )

    assert decision.answer_mode == AnswerMode.REFUSE
    assert decision.should_call_llm is False


def test_no_evidence_can_enter_warning_mode_when_explicitly_allowed() -> None:
    decision = decide_evidence_policy(
        retrieved=RetrievedContext(),
        settings=EvidencePolicySettings(
            no_evidence_policy=NoEvidencePolicy.ANSWER_WITH_WARNING,
            allow_ungrounded_answer=True,
        ),
        mcp_observations=[],
    )

    assert decision.answer_mode is AnswerMode.UNGROUNDED_WARNING
    assert decision.should_call_llm is True


def test_minimum_evidence_threshold_zero_does_not_auto_pass() -> None:
    decision = decide_evidence_policy(
        retrieved=RetrievedContext(),
        settings=EvidencePolicySettings(
            no_evidence_policy=NoEvidencePolicy.REFUSE,
            min_local_evidence_docs=0,
            min_external_evidence_items=0,
        ),
        mcp_observations=[],
    )

    assert decision.answer_mode == AnswerMode.REFUSE
    assert decision.local_evidence_status == "insufficient"
    assert decision.external_evidence_status == "skipped"


def test_invalid_evidence_policy_payload_fails_closed_to_refuse() -> None:
    from backend.workflows.research.policies.evidence import EvidencePolicyDecision

    decision = EvidencePolicyDecision.from_payload({"answer_mode": "bad_value"})

    assert decision.answer_mode == AnswerMode.REFUSE
    assert decision.should_call_llm is False
    assert decision.reason == "invalid evidence policy payload"
