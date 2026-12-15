from __future__ import annotations

from collections.abc import Sequence

from backend.domain.trust import ClaimVerdict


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
