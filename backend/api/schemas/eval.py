from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EvalStartRequest(BaseModel):
    mode: str | None = None
    use_llm: bool | None = None


class EvalStartResponse(BaseModel):
    ok: bool
    message: str
    status_url: str
    report_url: str


class EvalStatusResponse(BaseModel):
    status: str
    error: str


class EvalReportResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    faithfulness: float | None = None
    answer_relevancy: float | None = None
    context_precision: float | None = None
    context_recall: float | None = None
    total_questions: int | None = None
    llm_used: bool | None = None
    mode: str | None = None
    elapsed_total_s: float | None = None
    rows: list[dict[str, Any]] = Field(default_factory=list)
