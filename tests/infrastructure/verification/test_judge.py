from backend.domain.trust import ClaimVerdict
from backend.infrastructure.verification.judge import parse_judge_payload


def test_parse_judge_payload_returns_claim_verdicts() -> None:
    payload = {
        "claims": [
            {
                "claim": "Layered oxide improves rate capability.",
                "verdict": "supported",
                "evidence_ids": [1],
                "reasoning": "Evidence[1] states this directly.",
                "failure_type": "condition_mismatch",
            }
        ],
        "overall_confidence": 0.82,
    }

    confidence, verdicts = parse_judge_payload(payload)

    assert confidence == 0.82
    assert verdicts == [
        ClaimVerdict(
            claim="Layered oxide improves rate capability.",
            verdict="supported",
            evidence_ids=[1],
            reasoning="Evidence[1] states this directly.",
            failure_type="condition_mismatch",
        )
    ]


def test_parse_judge_payload_treats_malformed_confidence_as_zero() -> None:
    for raw_confidence in (None, "", "not-a-number"):
        confidence, verdicts = parse_judge_payload(
            {
                "overall_confidence": raw_confidence,
                "claims": [],
            }
        )

        assert confidence == 0.0
        assert verdicts == []


def test_parse_judge_payload_treats_non_list_claims_as_empty() -> None:
    for raw_claims in (None, "not-a-list"):
        confidence, verdicts = parse_judge_payload(
            {
                "overall_confidence": 0.4,
                "claims": raw_claims,
            }
        )

        assert confidence == 0.4
        assert verdicts == []


def test_parse_judge_payload_normalizes_non_list_evidence_ids() -> None:
    _, verdicts = parse_judge_payload(
        {
            "overall_confidence": None,
            "claims": [
                {"claim": "A", "verdict": "supported", "evidence_ids": 3},
                {"claim": "B", "verdict": "supported", "evidence_ids": None},
                {"claim": "C", "verdict": "supported", "evidence_ids": "12"},
            ],
        }
    )

    assert [verdict.evidence_ids for verdict in verdicts] == [[3], [], []]
