from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.deps import get_research_chat_service
from backend.api.schemas.chat import ChatRequest, ChatResponse
from backend.application.research_chat.dto import ResearchChatRequest
from backend.application.research_chat.presenter import to_chat_response
from backend.application.research_chat.service import ResearchChatService

router = APIRouter(tags=["chat"])


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Run the phase-2 research workflow",
)
async def chat(
    request: ChatRequest,
    service: Annotated[ResearchChatService, Depends(get_research_chat_service)],
) -> ChatResponse:
    """Stable frontend-compatible chat endpoint backed by the phase-2 workflow."""

    application_request = ResearchChatRequest.model_validate(request.model_dump())
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, service.run, application_request)
    return to_chat_response(result.answer)
