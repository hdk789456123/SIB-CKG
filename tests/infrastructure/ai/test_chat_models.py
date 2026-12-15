from __future__ import annotations

from pathlib import Path

import pytest

from backend.config.settings import AppSettings
from backend.infrastructure.ai.chat_models import ChatModelRegistry, ChatRole
from backend.infrastructure.ai.embeddings import EmbeddingRegistry, EmbeddingRole


class DummyModel:
    def __init__(self, model: str) -> None:
        self.model = model


def test_registry_selects_model_by_role(monkeypatch) -> None:
    settings = AppSettings(
        _env_file=None,
        chat_primary_provider="openai",
        chat_primary_model="gpt-primary",
        chat_fast_provider="openai",
        chat_fast_model="gpt-fast",
        chat_judge_provider="openai",
        chat_judge_model="gpt-judge",
    )

    def fake_init_chat_model(model: str, *, model_provider: str, **_: object) -> DummyModel:
        assert model_provider == "openai"
        return DummyModel(model)

    monkeypatch.setattr("backend.infrastructure.ai.chat_models.init_chat_model", fake_init_chat_model)

    registry = ChatModelRegistry(settings)

    assert registry.get(ChatRole.PRIMARY).model == "gpt-primary"
    assert registry.get(ChatRole.FAST).model == "gpt-fast"
    assert registry.get(ChatRole.JUDGE).model == "gpt-judge"


def test_embedding_text_aliases_map_from_existing_env_names() -> None:
    settings = AppSettings(
        _env_file=None,
        embedding_model="BAAI/bge-m3",
        image_embedding_model="OFA-Sys/chinese-clip-vit-base-patch16",
    )

    registry = EmbeddingRegistry(settings)

    assert registry.resolve(EmbeddingRole.TEXT).model == "BAAI/bge-m3"
    assert registry.resolve(EmbeddingRole.IMAGE).model == "OFA-Sys/chinese-clip-vit-base-patch16"


@pytest.fixture
def judge_dotenv(tmp_path: Path, monkeypatch) -> Path:
    for name in ("CHAT_JUDGE_BASE_URL", "CHAT_JUDGE_API_KEY", "OPENAI_BASE_URL", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / ".env"
    path.write_text(
        "OPENAI_BASE_URL=https://generator.example/v1\nOPENAI_API_KEY=fixture-generator\n"
        "CHAT_JUDGE_BASE_URL=https://judge.example/v1\nCHAT_JUDGE_API_KEY=fixture-judge\n",
        encoding="utf-8",
    )
    return path


def test_judge_endpoint_and_credential_load_from_dotenv(judge_dotenv: Path) -> None:
    settings = AppSettings(_env_file=judge_dotenv, chat_primary_provider="openai", chat_primary_model="same-model")
    registry = ChatModelRegistry(settings)
    primary, judge = registry._resolve(ChatRole.PRIMARY), registry._resolve(ChatRole.JUDGE)
    assert primary.kwargs["base_url"] == "https://generator.example/v1"
    assert judge.kwargs["base_url"] == "https://judge.example/v1"
    assert judge.kwargs["api_key"] == "fixture-judge"
    assert registry.judge_is_independent() is True


def test_exported_judge_config_overrides_dotenv_and_is_snapshotted(judge_dotenv: Path, monkeypatch) -> None:
    monkeypatch.setenv("CHAT_JUDGE_BASE_URL", "https://exported.example/v1")
    monkeypatch.setenv("CHAT_JUDGE_API_KEY", "fixture-exported")
    settings = AppSettings(_env_file=judge_dotenv, chat_primary_provider="openai")
    monkeypatch.setenv("CHAT_JUDGE_BASE_URL", "https://later.example/v1")
    judge = ChatModelRegistry(settings)._resolve(ChatRole.JUDGE)
    assert judge.kwargs["base_url"] == "https://exported.example/v1"
    assert judge.kwargs["api_key"] == "fixture-exported"


def test_unset_judge_config_uses_primary_endpoint_and_credential(monkeypatch) -> None:
    monkeypatch.delenv("CHAT_JUDGE_BASE_URL", raising=False)
    monkeypatch.delenv("CHAT_JUDGE_API_KEY", raising=False)
    settings = AppSettings(
        _env_file=None, chat_primary_provider="openai", chat_primary_model="primary-model",
        openai_base_url="https://primary.example/v1", openai_api_key="fixture-primary",
    )
    registry = ChatModelRegistry(settings)
    judge = registry._resolve(ChatRole.JUDGE)
    assert judge.model == "primary-model"
    assert judge.kwargs["base_url"] == "https://primary.example/v1"
    assert judge.kwargs["api_key"] == "fixture-primary"
    assert registry.judge_is_independent() is False


def test_blank_judge_values_fall_back_independently(monkeypatch) -> None:
    monkeypatch.delenv("CHAT_JUDGE_BASE_URL", raising=False)
    monkeypatch.delenv("CHAT_JUDGE_API_KEY", raising=False)
    settings = AppSettings(
        _env_file=None, chat_primary_provider="openai", chat_primary_model="primary-model",
        chat_judge_model="judge-model", chat_judge_base_url="  ", chat_judge_api_key="fixture-judge",
        openai_base_url="https://primary.example/v1", openai_api_key="fixture-primary",
    )
    registry = ChatModelRegistry(settings)
    judge = registry._resolve(ChatRole.JUDGE)
    assert judge.kwargs["base_url"] == "https://primary.example/v1"
    assert judge.kwargs["api_key"] == "fixture-judge"
    assert registry.judge_is_independent() is True
