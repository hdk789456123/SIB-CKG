from backend.infrastructure.verification.self_reflection import apply_self_rag_revision
from backend.workflows.research.contracts import SelfRAGReflection


def test_apply_self_rag_revision_returns_revised_answer_and_reflections() -> None:
    payload = {
        "unsupported_claims": [
            {
                "claim": "Capacity is 200 mAh g-1",
                "issue": "No supporting evidence",
                "action": "revise",
            }
        ],
        "revised_answer": "Capacity evidence is insufficient.",
    }

    revised_answer, reflections = apply_self_rag_revision(
        original_answer="Capacity is 200 mAh g-1.",
        payload=payload,
    )

    assert revised_answer == "Capacity evidence is insufficient."
    assert reflections == [
        SelfRAGReflection(
            claim="Capacity is 200 mAh g-1",
            is_supported=False,
            reasoning="No supporting evidence",
            action="revise",
        )
    ]


def test_apply_self_rag_revision_falls_back_to_original_answer_and_skips_malformed_claims() -> None:
    revised_answer, reflections = apply_self_rag_revision(
        original_answer="Original answer.",
        payload={
            "revised_answer": "   ",
            "unsupported_claims": [
                "not-a-dict",
                {
                    "claim": "Supported claim",
                    "issue": "Evidence is present",
                    "action": "keep",
                },
            ],
        },
    )

    assert revised_answer == "Original answer."
    assert reflections == [
        SelfRAGReflection(
            claim="Supported claim",
            is_supported=True,
            reasoning="Evidence is present",
            action="keep",
        )
    ]


def test_apply_self_rag_revision_sanitizes_malformed_scalar_claim_fields() -> None:
    revised_answer, reflections = apply_self_rag_revision(
        original_answer="Original answer.",
        payload={
            "unsupported_claims": [
                {
                    "claim": None,
                    "issue": 123,
                    "action": None,
                },
                {
                    "claim": ["not", "text"],
                    "issue": {"detail": "not text"},
                    "action": "unknown",
                },
            ],
        },
    )

    assert revised_answer == "Original answer."
    assert reflections == [
        SelfRAGReflection(claim="", is_supported=True, reasoning="", action="keep"),
        SelfRAGReflection(claim="", is_supported=True, reasoning="", action="keep"),
    ]


def test_apply_self_rag_revision_preserves_remove_action() -> None:
    revised_answer, reflections = apply_self_rag_revision(
        original_answer="Original answer.",
        payload={
            "revised_answer": "Revised answer.",
            "unsupported_claims": [
                {
                    "claim": "Unsupported number",
                    "issue": "No evidence in retrieved documents",
                    "action": "remove",
                }
            ],
        },
    )

    assert revised_answer == "Revised answer."
    assert reflections == [
        SelfRAGReflection(
            claim="Unsupported number",
            is_supported=False,
            reasoning="No evidence in retrieved documents",
            action="remove",
        )
    ]
