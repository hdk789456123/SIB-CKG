from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from backend.domain.chat import ResearchAnswer, TaskType


class PlanPayload(BaseModel):
    task_type: TaskType
    sub_tasks: list[str]
    retrieval_focus: list[str]
    expected_output_format: str
    entities: list[str]


class PlanEvent(BaseModel):
    event: Literal["plan"] = "plan"
    data: PlanPayload


class TokenEvent(BaseModel):
    event: Literal["token"] = "token"
    text: str


class DoneEvent(BaseModel):
    event: Literal["done"] = "done"
    response: ResearchAnswer


class ErrorEvent(BaseModel):
    event: Literal["error"] = "error"
    message: str


StreamEvent = PlanEvent | TokenEvent | DoneEvent | ErrorEvent
