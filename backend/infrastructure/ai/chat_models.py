from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from langchain.chat_models import init_chat_model

from backend.config.settings import AppSettings


class ChatRole(StrEnum):
    PRIMARY = "primary"
    FAST = "fast"
    JUDGE = "judge"


@dataclass(frozen=True, slots=True)
class ResolvedChatModel:
    provider: str
    model: str
    kwargs: dict[str, Any]


PROFILE_DEFAULTS: dict[str, dict[ChatRole, tuple[str, str]]] = {
    "balanced": {
        ChatRole.PRIMARY: ("openai", "gpt-4.1-mini"),
        ChatRole.FAST: ("openai", "gpt-4.1-mini"),
        ChatRole.JUDGE: ("openai", "gpt-4.1-mini"),
    },
    "high_performance": {
        ChatRole.PRIMARY: ("openai", "gpt-4.1"),
        ChatRole.FAST: ("openai", "gpt-4.1-mini"),
        ChatRole.JUDGE: ("openai", "gpt-4.1"),
    },
    "low_cost": {
        ChatRole.PRIMARY: ("openai", "gpt-4.1-mini"),
        ChatRole.FAST: ("openai", "gpt-4.1-nano"),
        ChatRole.JUDGE: ("openai", "gpt-4.1-nano"),
    },
}


class ChatModelRegistry:
    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings
        self._models: dict[ChatRole, Any] = {}

    def is_configured(self, role: ChatRole) -> bool:
        resolved = self._resolve(role)
        provider = resolved.provider.strip().lower()
        model = resolved.model.strip()
        return bool(model) and provider not in {"", "none"}

    def get(self, role: ChatRole) -> Any:
        if role not in self._models:
            resolved = self._resolve(role)
            self._models[role] = init_chat_model(
                resolved.model,
                model_provider=resolved.provider,
                **resolved.kwargs,
            )
        return self._models[role]

    def _resolve(self, role: ChatRole) -> ResolvedChatModel:
        defaults = PROFILE_DEFAULTS.get(
            self._settings.default_chat_profile,
            PROFILE_DEFAULTS["balanced"],
        )
        provider, model = defaults[role]

        if role is ChatRole.PRIMARY:
            provider = self._settings.chat_primary_provider or provider
            model = self._settings.chat_primary_model or model
        elif role is ChatRole.FAST:
            provider = self._settings.chat_fast_provider or self._settings.chat_primary_provider or provider
            model = self._settings.chat_fast_model or self._settings.chat_primary_model or model
        elif role is ChatRole.JUDGE:
            provider = self._settings.chat_judge_provider or self._settings.chat_primary_provider or provider
            model = self._settings.chat_judge_model or self._settings.chat_primary_model or model

        kwargs: dict[str, Any] = {"temperature": self._settings.temperature}
        if provider == "openai":
            if self._settings.openai_api_key:
                kwargs["api_key"] = self._settings.openai_api_key
            if self._settings.openai_base_url:
                kwargs["base_url"] = self._settings.openai_base_url
        return ResolvedChatModel(provider=provider, model=model, kwargs=kwargs)
