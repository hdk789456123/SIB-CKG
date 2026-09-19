from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ConversationMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1)
    mode: str | None = None
    history: list[ConversationMessage] = Field(default_factory=list)
    session_id: str = ""
    user_id: str = ""


class GraphRAGInfo(BaseModel):
    entities: list[str] = Field(default_factory=list)
    community_summaries: list[str] = Field(default_factory=list)
    graph_context: str = ""


class CRAGInfo(BaseModel):
    decision: str
    refined_docs_count: int = 0


class SelfRAGReflection(BaseModel):
    claim: str
    is_supported: bool
    reasoning: str = ""
    action: str


class LLMJudgeClaim(BaseModel):
    claim: str
    verdict: str
    evidence_ids: list[int] = Field(default_factory=list)
    reasoning: str = ""


class ChatResponse(BaseModel):
    task_type: str
    plan: dict[str, Any]
    result: dict[str, Any]
    citations: list[dict[str, Any]]
    trust_report: dict[str, Any] | None = None
    traces: list[dict[str, Any]]
    graph_rag: GraphRAGInfo | None = None
    crag: CRAGInfo | None = None
    self_rag: list[SelfRAGReflection] | None = None
    llm_judge: list[LLMJudgeClaim] | None = None
