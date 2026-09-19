from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from backend.api.schemas.chat import ChatResponse
from backend.application.research_chat.events import (
    DoneEvent,
    ErrorEvent,
    PlanEvent,
    StreamEvent,
    TokenEvent,
)
from backend.domain.chat import ResearchAnswer


def to_chat_response_payload(answer: ResearchAnswer | Mapping[str, Any]) -> dict[str, Any]:
    payload = answer.model_dump(mode="json") if isinstance(answer, ResearchAnswer) else dict(answer)
    return ChatResponse.model_validate(payload).model_dump(mode="json")


def to_chat_response(answer: ResearchAnswer | Mapping[str, Any]) -> ChatResponse:
    return ChatResponse.model_validate(to_chat_response_payload(answer))


def to_sse_frame(event: StreamEvent) -> str:
    if isinstance(event, PlanEvent):
        payload = event.data.model_dump(mode="json")
    elif isinstance(event, TokenEvent):
        payload = {"text": event.text}
    elif isinstance(event, DoneEvent):
        payload = to_chat_response_payload(event.response)
    elif isinstance(event, ErrorEvent):
        payload = {"message": event.message}
    else:  # pragma: no cover - exhaustiveness fallback
        payload = {}
    return f"event: {event.event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
