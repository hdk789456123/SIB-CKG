from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.deps import get_tasks_service
from backend.api.schemas.chat import ChatRequest, ChatResponse
from backend.application.tasks.service import TasksService

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("/run", response_model=ChatResponse)
def run_task(
    request: ChatRequest,
    service: Annotated[TasksService, Depends(get_tasks_service)],
) -> ChatResponse:
    payload = service.run(
        query=request.query,
        mode=request.mode,
        history=[message.model_dump() for message in request.history],
        session_id=request.session_id,
        user_id=request.user_id,
    )
    return ChatResponse.model_validate(payload)
