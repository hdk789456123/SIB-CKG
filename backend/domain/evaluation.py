from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EvalRow(BaseModel):
    model_config = ConfigDict(extra="allow")

    question: str | None = None
    answer: str | None = None
    ground_truth: str | None = None
    faithfulness: float | None = None
    answer_relevancy: float | None = None
    context_precision: float | None = None
    context_recall: float | None = None
    elapsed_s: float | None = None


class EvalReport(BaseModel):
    model_config = ConfigDict(extra="allow")

    faithfulness: float | None = None
    answer_relevancy: float | None = None
    context_precision: float | None = None
    context_recall: float | None = None
    total_questions: int | None = None
    llm_used: bool | None = None
    mode: str | None = None
    elapsed_total_s: float | None = None
    rows: list[EvalRow | dict[str, Any]] = Field(default_factory=list)
