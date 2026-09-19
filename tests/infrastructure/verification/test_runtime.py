from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from backend.config.containers import Container
from backend.config.settings import AppSettings
from backend.infrastructure.verification.runtime import VerificationRuntimeSettings


def test_app_settings_reads_phase5_env_aliases(monkeypatch) -> None:
    monkeypatch.setenv("SELF_RAG_ENABLED", "false")
    monkeypatch.setenv("SELF_RAG_MAX_REFLECTIONS", "3")
    monkeypatch.setenv("CRAG_ENABLED", "true")
    monkeypatch.setenv("CRAG_CONFIDENCE_HIGH", "0.8")
    monkeypatch.setenv("CRAG_CONFIDENCE_LOW", "0.25")
    monkeypatch.setenv("LLM_JUDGE_ENABLED", "false")

    settings = AppSettings()

    assert settings.self_rag_enabled is False
    assert settings.self_rag_max_reflections == 3
    assert settings.crag_enabled is True
    assert settings.crag_confidence_high == 0.8
    assert settings.crag_confidence_low == 0.25
    assert settings.llm_judge_enabled is False


def test_verification_runtime_from_app_settings() -> None:
    settings = AppSettings(
        self_rag_enabled=True,
        self_rag_max_reflections=2,
        crag_enabled=True,
        crag_confidence_high=0.7,
        crag_confidence_low=0.3,
        llm_judge_enabled=True,
    )

    runtime = VerificationRuntimeSettings.from_app_settings(settings)

    assert runtime.self_rag_enabled is True
    assert runtime.self_rag_max_reflections == 2
    assert runtime.crag_enabled is True
    assert runtime.crag_confidence_high == 0.7
    assert runtime.crag_confidence_low == 0.3
    assert runtime.llm_judge_enabled is True


def test_container_exposes_verification_runtime() -> None:
    container = Container(AppSettings(self_rag_max_reflections=4, crag_confidence_high=0.85))

    runtime = container.verification_runtime

    assert isinstance(runtime, VerificationRuntimeSettings)
    assert runtime.self_rag_max_reflections == 4
    assert runtime.crag_confidence_high == 0.85


def test_verification_runtime_is_frozen_and_slots_based() -> None:
    runtime = VerificationRuntimeSettings.from_app_settings(AppSettings())

    with pytest.raises(FrozenInstanceError):
        runtime.self_rag_enabled = False

    with pytest.raises((AttributeError, TypeError, FrozenInstanceError)):
        runtime.extra = "not-allowed"
