from __future__ import annotations

import os

from langsmith.utils import get_env_var

from backend.config.settings import AppSettings
from backend.infrastructure.integrations.langsmith import enable_langsmith_tracing


def _clear_langsmith_env_cache() -> None:
    cache_clear = getattr(get_env_var, "cache_clear", None)
    if callable(cache_clear):
        cache_clear()


def test_enable_langsmith_tracing_sets_langchain_env(monkeypatch) -> None:
    settings = AppSettings(
        _env_file=None,
        langsmith_tracing=True,
        langsmith_api_key="secret",
        langsmith_project="sib-ckg",
        langsmith_endpoint="https://api.smith.langchain.com",
    )
    monkeypatch.delenv("LANGCHAIN_TRACING_V2", raising=False)
    monkeypatch.delenv("LANGCHAIN_API_KEY", raising=False)
    monkeypatch.delenv("LANGCHAIN_PROJECT", raising=False)
    monkeypatch.delenv("LANGCHAIN_ENDPOINT", raising=False)

    enabled = enable_langsmith_tracing(settings)

    assert enabled is True
    assert __import__("os").environ["LANGCHAIN_TRACING_V2"] == "true"
    assert __import__("os").environ["LANGCHAIN_API_KEY"] == "secret"
    monkeypatch.delenv("LANGCHAIN_TRACING_V2", raising=False)
    monkeypatch.delenv("LANGCHAIN_API_KEY", raising=False)
    monkeypatch.delenv("LANGCHAIN_PROJECT", raising=False)
    monkeypatch.delenv("LANGCHAIN_ENDPOINT", raising=False)


def test_enable_langsmith_tracing_is_noop_when_disabled(monkeypatch) -> None:
    settings = AppSettings(_env_file=None, langsmith_tracing=False, langsmith_api_key="")
    monkeypatch.delenv("LANGCHAIN_TRACING_V2", raising=False)

    enabled = enable_langsmith_tracing(settings)

    assert enabled is False
    assert "LANGCHAIN_TRACING_V2" not in __import__("os").environ


def test_enable_langsmith_tracing_disabled_state_clears_stale_env_and_cache(monkeypatch) -> None:
    enabled_settings = AppSettings(
        _env_file=None,
        langsmith_tracing=True,
        langsmith_api_key="secret",
        langsmith_project="sib-ckg",
        langsmith_endpoint="https://api.smith.langchain.com",
    )
    disabled_settings = AppSettings(_env_file=None, langsmith_tracing=False, langsmith_api_key="")
    monkeypatch.delenv("LANGCHAIN_TRACING_V2", raising=False)
    monkeypatch.delenv("LANGCHAIN_API_KEY", raising=False)
    monkeypatch.delenv("LANGCHAIN_PROJECT", raising=False)
    monkeypatch.delenv("LANGCHAIN_ENDPOINT", raising=False)
    _clear_langsmith_env_cache()

    assert enable_langsmith_tracing(enabled_settings) is True
    assert get_env_var("TRACING_V2", default="") == "true"
    assert get_env_var("API_KEY", default="") == "secret"

    assert enable_langsmith_tracing(disabled_settings) is False
    assert "LANGCHAIN_TRACING_V2" not in os.environ
    assert "LANGCHAIN_API_KEY" not in os.environ
    assert get_env_var("TRACING_V2", default="") == ""
    assert get_env_var("API_KEY", default="") == ""
