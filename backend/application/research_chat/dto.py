from __future__ import annotations

from pydantic import BaseModel, Field

from backend.domain.chat import ResearchAnswer


class ResearchChatMessage(BaseModel):
    role: str
    content: str


class ResearchChatRequest(BaseModel):
    query: str = Field(..., min_length=1)
    mode: str | None = None
    history: list[ResearchChatMessage] = Field(default_factory=list)
    session_id: str = ""
    user_id: str = ""


class ResearchChatResult(BaseModel):
    answer: ResearchAnswer
