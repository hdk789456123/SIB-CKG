from __future__ import annotations

from pydantic import BaseModel, Field


class ClaimVerdict(BaseModel):
    claim: str
    verdict: str
    evidence_ids: list[int] = Field(default_factory=list)
    reasoning: str = ""
    failure_type: str | None = None


class TrustReport(BaseModel):
    answer_supported: bool = False
    evidence_overlap: float = 0.0
    unique_sources: int = 0
    recommendation: str = ""
    confidence: float | None = None
    judge_mode: str | None = None
    claim_verdicts: list[ClaimVerdict] = Field(default_factory=list)
