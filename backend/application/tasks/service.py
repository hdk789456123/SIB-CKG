from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from backend.application.research_chat.dto import ResearchChatRequest
from backend.application.research_chat.presenter import to_chat_response_payload
from backend.application.research_chat.service import ResearchChatService
from backend.domain.chat import ResearchAnswer


@dataclass(slots=True)
class TasksService:
    chat_service: ResearchChatService

    def run(
        self,
        *,
        query: str,
        mode: str | None,
        history: list[dict[str, Any]],
        session_id: str,
        user_id: str,
    ) -> dict[str, Any]:
        request = ResearchChatRequest.model_validate(
            {
                "query": query,
                "mode": mode,
                "history": history,
                "session_id": session_id,
                "user_id": user_id,
            }
        )
        result = self.chat_service.run(request)
        answer = result.answer
        if isinstance(answer, ResearchAnswer):
            return to_chat_response_payload(answer)
        if isinstance(answer, Mapping):
            return to_chat_response_payload(answer)
        raise TypeError(
            "Unsupported research chat answer type for tasks compatibility: "
            f"{type(answer).__name__}"
        )
