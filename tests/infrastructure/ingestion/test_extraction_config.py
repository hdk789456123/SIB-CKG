"""Guard the extraction model role (plan v2, R2 / ADR-7).

``ExtractionSettings.model`` falls back to ``CHAT_PRIMARY_MODEL`` when ``EXTRACTION_MODEL`` is
unset. That fallback was harmless while every role shared one model, but it makes the extractor
silently inherit the flagship tier once PRIMARY moves up — a 4-5x cost increase over ~2200
papers. These tests pin both directions of the fallback so it cannot regress unnoticed.
"""

from __future__ import annotations

import pytest

from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings


def test_extraction_model_uses_dedicated_setting_over_chat_primary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHAT_PRIMARY_MODEL", "qwen4-max")
    monkeypatch.setenv("EXTRACTION_MODEL", "qwen3.7-plus")

    settings = ExtractionSettings(_env_file=None)  # type: ignore[call-arg]

    assert settings.model == "qwen3.7-plus"


def test_extraction_model_falls_back_to_chat_primary_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHAT_PRIMARY_MODEL", "qwen4-max")
    monkeypatch.delenv("EXTRACTION_MODEL", raising=False)

    settings = ExtractionSettings(_env_file=None)  # type: ignore[call-arg]

    assert settings.model == "qwen4-max"


def test_extraction_model_has_a_sane_standalone_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CHAT_PRIMARY_MODEL", raising=False)
    monkeypatch.delenv("EXTRACTION_MODEL", raising=False)

    settings = ExtractionSettings(_env_file=None)  # type: ignore[call-arg]

    assert settings.model == "qwen-plus"


def test_repository_env_pins_extraction_model_away_from_primary() -> None:
    """The shipped .env must set EXTRACTION_MODEL, not rely on the fallback."""
    from pathlib import Path

    env_path = Path(__file__).resolve().parents[3] / ".env.example"
    if not env_path.exists():
        pytest.skip("no env template in this checkout")

    text = env_path.read_text(encoding="utf-8")
    if "CHAT_PRIMARY_MODEL" not in text:
        pytest.skip("env template does not configure chat models")

    assert "EXTRACTION_MODEL=" in text, (
        "EXTRACTION_MODEL must be stated explicitly, otherwise the extractor inherits "
        "CHAT_PRIMARY_MODEL and pays flagship prices for ~2200 papers"
    )
