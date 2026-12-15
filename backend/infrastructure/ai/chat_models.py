from __future__ import annotations

import json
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
        self._models: dict[tuple[ChatRole, int | None, bool, bool, str], Any] = {}

    def is_configured(self, role: ChatRole) -> bool:
        resolved = self._resolve(role)
        provider = resolved.provider.strip().lower()
        model = resolved.model.strip()
        return bool(model) and provider not in {"", "none"}

    def get(
        self, role: ChatRole, *, max_tokens: int | None = None, disable_thinking: bool = False,
        json_output: bool = False,
        output_schema: dict[str, Any] | None = None,
    ) -> Any:
        """Keep compact task limits separate from the ordinary role's model."""
        if max_tokens is not None and (type(max_tokens) is not int or max_tokens <= 0):
            raise ValueError("max_tokens must be a positive integer")
        schema_key = json.dumps(output_schema, sort_keys=True) if output_schema is not None else ""
        key = (role, max_tokens, disable_thinking, json_output, schema_key)
        if key not in self._models:
            resolved = self._resolve(role)
            kwargs = dict(resolved.kwargs)
            if max_tokens is not None:
                kwargs["max_tokens"] = max_tokens
            if json_output and resolved.provider == "openai":
                kwargs["model_kwargs"] = {"response_format": {"type": "json_object"}}
            if output_schema is not None and resolved.provider == "openai":
                kwargs["model_kwargs"] = {"response_format": {"type": "json_schema", "json_schema": {
                    "name": "compact_judge", "strict": True, "schema": output_schema,
                }}}
            if disable_thinking and resolved.provider == "openai" and resolved.model.lower().startswith(("qwen", "deepseek")):
                kwargs["extra_body"] = {"enable_thinking": False}
            self._models[key] = init_chat_model(
                resolved.model,
                model_provider=resolved.provider,
                **kwargs,
            )
        return self._models[key]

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
            if self._settings.chat_sdk_max_retries is not None:
                kwargs["max_retries"] = self._settings.chat_sdk_max_retries
            if self._settings.openai_api_key:
                kwargs["api_key"] = self._settings.openai_api_key
            if self._settings.openai_base_url:
                kwargs["base_url"] = self._settings.openai_base_url
            if role is ChatRole.JUDGE:
                # Plan v2 ADR-7: the judge may live on a different endpoint / model family
                # than the generator, to avoid self-evaluation bias. Unset = previous behaviour.
                judge_base_url = self._settings.chat_judge_base_url.strip()
                judge_api_key = self._settings.chat_judge_api_key.strip()
                if judge_base_url:
                    kwargs["base_url"] = judge_base_url
                if judge_api_key:
                    kwargs["api_key"] = judge_api_key
        return ResolvedChatModel(provider=provider, model=model, kwargs=kwargs)

    def judge_is_independent(self) -> bool:
        """True when the judge differs from the generator in model or endpoint."""
        primary, judge = self._resolve(ChatRole.PRIMARY), self._resolve(ChatRole.JUDGE)
        return (primary.model, primary.kwargs.get("base_url")) != (judge.model, judge.kwargs.get("base_url"))
