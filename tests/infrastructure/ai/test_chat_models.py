from __future__ import annotations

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
