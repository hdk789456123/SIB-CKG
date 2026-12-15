from __future__ import annotations

from backend.config.containers import Container
from backend.config.settings import AppSettings
from backend.infrastructure.ai.embeddings import (
    EmbeddingRegistry,
    EmbeddingRole,
    RerankerRegistry,
    VisionModelRegistry,
)
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings


def test_embedding_registry_prefers_explicit_text_override() -> None:
    settings = AppSettings(
        _env_file=None,
        embedding_text_provider="huggingface",
        embedding_text_model="BAAI/bge-m3",
        embedding_device="cpu",
    )
    registry = EmbeddingRegistry(settings)

    resolved = registry.resolve(EmbeddingRole.TEXT)

    assert resolved.provider == "huggingface"
    assert resolved.model == "BAAI/bge-m3"
    assert resolved.kwargs["device"] == "cpu"


def test_legacy_embedding_kwargs_fallback_when_new_slots_absent() -> None:
    settings = AppSettings(
        _env_file=None,
        embedding_model="legacy-text",
        image_embedding_model="legacy-image",
    )

    registry = EmbeddingRegistry(settings)
    runtime = RetrievalRuntimeSettings.from_app_settings(settings)

    assert registry.resolve(EmbeddingRole.TEXT).model == "legacy-text"
    assert registry.resolve(EmbeddingRole.IMAGE).model == "legacy-image"
    assert runtime.embedding_model == "legacy-text"
    assert runtime.image_embedding_model == "legacy-image"


def test_new_embedding_slots_win_over_legacy_values() -> None:
    settings = AppSettings(_env_file=None)
    settings.embedding_text_model = "new-text"
    settings.embedding_model = "legacy-text"
    settings.embedding_image_model = "new-image"
    settings.image_embedding_model = "legacy-image"

    registry = EmbeddingRegistry(settings)
    runtime = RetrievalRuntimeSettings.from_app_settings(settings)

    assert registry.resolve(EmbeddingRole.TEXT).model == "new-text"
    assert registry.resolve(EmbeddingRole.IMAGE).model == "new-image"
    assert runtime.embedding_model == "new-text"
    assert runtime.image_embedding_model == "new-image"


def test_env_file_prefers_new_slots_over_legacy_fallbacks(tmp_path) -> None:
    env_file = tmp_path / ".env.test"
    env_file.write_text(
        "\n".join(
            [
                "EMBEDDING_MODEL=legacy-text-from-env",
                "EMBEDDING_TEXT_MODEL=new-text-from-env",
                "IMAGE_EMBEDDING_MODEL=legacy-image-from-env",
                "EMBEDDING_IMAGE_MODEL=new-image-from-env",
            ]
        ),
        encoding="utf-8",
    )

    settings = AppSettings(_env_file=env_file)
    registry = EmbeddingRegistry(settings)
    runtime = RetrievalRuntimeSettings.from_app_settings(settings)

    assert registry.resolve(EmbeddingRole.TEXT).model == "new-text-from-env"
    assert registry.resolve(EmbeddingRole.IMAGE).model == "new-image-from-env"
    assert runtime.embedding_model == "new-text-from-env"
    assert runtime.image_embedding_model == "new-image-from-env"


def test_container_retrieval_runtime_uses_provider_aware_resolution() -> None:
    settings = AppSettings(
        _env_file=None,
        embedding_text_provider="text-provider",
        embedding_text_model="text-model",
        embedding_image_provider="image-provider",
        embedding_image_model="image-model",
        reranker_provider="rerank-provider",
        reranker_model="rerank-model",
        vision_primary_provider="vision-provider",
        vision_primary_model="vision-model",
    )

    runtime = Container(settings).retrieval_runtime

    assert runtime.embedding_provider == "text-provider"
    assert runtime.embedding_model == "text-model"
    assert runtime.image_embedding_provider == "image-provider"
    assert runtime.image_embedding_model == "image-model"
    assert runtime.reranker_provider == "rerank-provider"
    assert runtime.reranker_model == "rerank-model"
    assert runtime.vision_primary_provider == "vision-provider"
    assert runtime.vision_primary_model == "vision-model"


def test_reranker_registry_uses_explicit_model() -> None:
    settings = AppSettings(
        _env_file=None,
        reranker_provider="huggingface",
        reranker_model="BAAI/bge-reranker-v2-m3",
    )
    registry = RerankerRegistry(settings)

    resolved = registry.resolve()

    assert resolved.provider == "huggingface"
    assert resolved.model == "BAAI/bge-reranker-v2-m3"


def test_reranker_registry_falls_back_to_embedding_device() -> None:
    """EMBEDDING_DEVICE alone must move the CrossEncoder off CPU, matching the embedding stack."""
    settings = AppSettings(_env_file=None, embedding_device="mps", reranker_device="")
    registry = RerankerRegistry(settings)

    assert registry.resolve().kwargs == {"device": "mps"}


def test_reranker_registry_prefers_dedicated_device() -> None:
    settings = AppSettings(_env_file=None, embedding_device="mps", reranker_device="cpu")
    registry = RerankerRegistry(settings)

    assert registry.resolve().kwargs == {"device": "cpu"}


def test_vision_registry_supports_disabled_provider() -> None:
    settings = AppSettings(
        _env_file=None,
        vision_primary_provider="none",
        vision_primary_model="",
    )
    registry = VisionModelRegistry(settings)

    assert registry.is_configured() is False
