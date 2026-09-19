from __future__ import annotations

from dataclasses import dataclass

from backend.config.settings import AppSettings


@dataclass(frozen=True, slots=True)
class VerificationRuntimeSettings:
    self_rag_enabled: bool
    self_rag_max_reflections: int
    crag_enabled: bool
    crag_confidence_high: float
    crag_confidence_low: float
    llm_judge_enabled: bool

    @classmethod
    def from_app_settings(cls, settings: AppSettings) -> VerificationRuntimeSettings:
        return cls(
            self_rag_enabled=settings.self_rag_enabled,
            self_rag_max_reflections=settings.self_rag_max_reflections,
            crag_enabled=settings.crag_enabled,
            crag_confidence_high=settings.crag_confidence_high,
            crag_confidence_low=settings.crag_confidence_low,
            llm_judge_enabled=settings.llm_judge_enabled,
        )
