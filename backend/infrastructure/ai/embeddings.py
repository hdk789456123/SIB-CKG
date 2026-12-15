from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from backend.config.settings import AppSettings


class EmbeddingRole(StrEnum):
    TEXT = "text"
    IMAGE = "image"


@dataclass(frozen=True, slots=True)
class ResolvedModel:
    provider: str
    model: str
    kwargs: dict[str, Any]


class EmbeddingRegistry:
    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings

    def resolve(self, role: EmbeddingRole) -> ResolvedModel:
        if role is EmbeddingRole.TEXT:
            return ResolvedModel(
                provider=self._settings.resolve_embedding_text_provider(),
                model=self._settings.resolve_embedding_text_model(),
                kwargs={"device": self._settings.embedding_device},
            )
        return ResolvedModel(
            provider=self._settings.resolve_embedding_image_provider(),
            model=self._settings.resolve_embedding_image_model(),
            kwargs={"device": self._settings.embedding_device},
        )


class RerankerRegistry:
    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings

    def resolve(self) -> ResolvedModel:
        return ResolvedModel(
            provider=self._settings.resolve_reranker_provider(),
            model=self._settings.reranker_model.strip(),
            kwargs={"device": self._settings.resolve_reranker_device()},
        )


class VisionModelRegistry:
    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings

    def is_configured(self) -> bool:
        provider = self._settings.resolve_vision_primary_provider()
        model = self._settings.resolve_vision_primary_model()
        return bool(model) and provider not in {"", "none"}

    def resolve(self) -> ResolvedModel:
        kwargs: dict[str, Any] = {}
        if self._settings.openai_base_url:
            kwargs["base_url"] = self._settings.openai_base_url
        return ResolvedModel(
            provider=self._settings.resolve_vision_primary_provider(),
            model=self._settings.resolve_vision_primary_model(),
            kwargs=kwargs,
        )
