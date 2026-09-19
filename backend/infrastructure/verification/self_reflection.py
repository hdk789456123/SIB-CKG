from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from backend.workflows.research.contracts import SelfRAGReflection

_VALID_ACTIONS = {"keep", "revise", "remove"}


def _sanitize_text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _sanitize_action(value: object) -> str:
    if not isinstance(value, str):
        return "keep"

    action = value.strip()
    return action if action in _VALID_ACTIONS else "keep"


def apply_self_rag_revision(*, original_answer: str, payload: dict[str, object]) -> tuple[str, list[SelfRAGReflection]]:
    revised = payload.get("revised_answer")
    revised_answer = revised.strip() if isinstance(revised, str) and revised.strip() else original_answer

    raw_claims = payload.get("unsupported_claims")
    claims: Iterable[Any] = raw_claims if isinstance(raw_claims, list) else ()

    reflections: list[SelfRAGReflection] = []
    for raw in claims:
        if not isinstance(raw, dict):
            continue

        action = _sanitize_action(raw.get("action"))
        reflections.append(
            SelfRAGReflection(
                claim=_sanitize_text(raw.get("claim")),
                is_supported=action == "keep",
                reasoning=_sanitize_text(raw.get("issue")),
                action=action,
            )
        )

    return revised_answer, reflections
