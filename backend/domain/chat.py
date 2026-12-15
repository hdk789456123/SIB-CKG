from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from backend.domain.citation import Citation
from backend.domain.trust import TrustReport


class TaskType(StrEnum):
    FACT_QA = "fact_qa"
    COMPARISON = "comparison"
    SUMMARY = "summary"
    REPORT = "report"
    QUANTITATIVE = "quantitative_query"


class ChatPlan(BaseModel):
    sub_tasks: list[str] = Field(default_factory=list)
    retrieval_focus: list[str] = Field(default_factory=list)
    expected_output_format: str = "answer"
    entities: list[str] = Field(default_factory=list)


class ChatTrace(BaseModel):
    name: str
    detail: str
    status: str = "completed"


class ResearchAnswer(BaseModel):
    task_type: TaskType = TaskType.FACT_QA
    plan: ChatPlan = Field(default_factory=ChatPlan)
    result: dict[str, Any] = Field(default_factory=dict)
    citations: list[Citation] = Field(default_factory=list)
    trust_report: TrustReport | None = None
    traces: list[ChatTrace] = Field(default_factory=list)
    evidence_policy: dict[str, Any] | None = None
    graph_rag: dict[str, Any] | None = None
    crag: dict[str, Any] | None = None
    self_rag: list[dict[str, Any]] | None = None
    llm_judge: list[dict[str, Any]] | None = None
