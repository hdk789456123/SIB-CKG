from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.domain.trust import ClaimVerdict


class CompactJudgePayload(BaseModel):
    """One bounded answer-level judgement, not an unbounded claim-by-claim essay."""

    model_config = ConfigDict(extra="forbid")
    score: Literal[0, 0.5, 1]
    reason: str = Field(min_length=1, max_length=80)
    evidence_ids: list[int] = Field(max_length=6)
    failure_type: Literal[
        "answer_correctable", "evidence_insufficient", "topic_mismatch", "condition_mismatch",
        "source_disallowed", "same_source_conflict", "evaluator_uncertain",
    ] | None = None

    @field_validator("score", mode="before")
    @classmethod
    def numeric_score(cls, value):
        if type(value) not in (int, float):
            raise ValueError("score must be numeric")
        return value

    @field_validator("evidence_ids", mode="before")
    @classmethod
    def integer_ids(cls, value):
        if not isinstance(value, list) or any(type(v) is not int or v < 1 for v in value):
            raise ValueError("evidence IDs must be positive integers")
        return value


def parse_compact_judge_payload(
    payload: dict[str, object], *, answer: str, evidence_count: int
) -> tuple[float, list[ClaimVerdict]]:
    result = CompactJudgePayload.model_validate(payload)
    if any(i > evidence_count for i in result.evidence_ids):
        raise ValueError("judge cited evidence outside the supplied list")
    if result.score > 0 and not result.evidence_ids:
        raise ValueError("positive support requires cited evidence")
    verdict = {0: "not_supported", 0.5: "partially_supported", 1: "supported"}[result.score]
    return float(result.score), [ClaimVerdict(
        claim=answer, verdict=verdict, evidence_ids=result.evidence_ids,
        reasoning=result.reason,
        failure_type=None if result.score == 1 else result.failure_type or "evaluator_uncertain",
    )]


def _coerce_confidence(value: object) -> float:
    try:
        if isinstance(value, int | float | str):
            return float(value)
        return 0.0
    except (TypeError, ValueError):
        return 0.0


def _coerce_claims(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _coerce_evidence_ids(value: object) -> list[int]:
    if value is None:
        return []
    if isinstance(value, int):
        return [value]
    if isinstance(value, Sequence) and not isinstance(value, str | bytes | bytearray):
        normalized: list[int] = []
        for item in value:
            if isinstance(item, int):
                normalized.append(item)
        return normalized
    return []


def parse_judge_payload(payload: dict[str, object]) -> tuple[float, list[ClaimVerdict]]:
    confidence = _coerce_confidence(payload.get("overall_confidence", 0.0))
    verdicts = [
        ClaimVerdict(
            claim=str(raw.get("claim", "")),
            verdict=str(raw.get("verdict", "not_supported")),
            evidence_ids=_coerce_evidence_ids(raw.get("evidence_ids")),
            reasoning=str(raw.get("reasoning", "")),
            failure_type=str(raw.get("failure_type")) if raw.get("failure_type") else None,
        )
        for raw in _coerce_claims(payload.get("claims", []))
    ]

    return confidence, verdicts
