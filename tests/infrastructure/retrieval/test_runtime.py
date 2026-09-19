from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.config.settings import AppSettings
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings


def test_app_settings_reads_retrieval_env_aliases(monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", "custom/raw")
    monkeypatch.setenv("PROCESSED_DIR", "custom/processed")
    monkeypatch.setenv("VECTOR_BACKEND", "milvus")
    monkeypatch.setenv("COLLECTION_NAME", "my_collection")
    monkeypatch.setenv("CHROMA_DIR", "custom/chroma")
    monkeypatch.setenv("MILVUS_URI", "http://milvus.local:19530")
    monkeypatch.setenv("EMBEDDING_MODEL", "text-embedding-3-large")
    monkeypatch.setenv("EMBEDDING_DEVICE", "cuda")
    monkeypatch.setenv("TOP_K", "9")
    monkeypatch.setenv("RETRIEVAL_MODE", "semantic")
    monkeypatch.setenv("HYBRID_ALPHA", "0.4")
    monkeypatch.setenv("BM25_K1", "1.2")
    monkeypatch.setenv("BM25_B", "0.66")
    monkeypatch.setenv("RERANKER_ENABLED", "true")
    monkeypatch.setenv("RERANKER_MODEL", "my-reranker")
    monkeypatch.setenv("HYDE_ENABLED", "1")
    monkeypatch.setenv("MULTIMODAL_ENABLED", "false")
    monkeypatch.setenv("IMAGE_INDEX_PATH", "custom/images/index.jsonl")
    monkeypatch.setenv("IMAGE_EMBEDDING_MODEL", "custom-clip")
    monkeypatch.setenv("IMAGE_TOP_K", "7")
    monkeypatch.setenv("IMAGE_SCORE_WEIGHT", "0.42")

    settings = AppSettings()

    assert settings.data_dir == Path("custom/raw")
    assert settings.processed_dir == Path("custom/processed")
    assert settings.vector_backend == "milvus"
    assert settings.collection_name == "my_collection"
    assert settings.chroma_dir == Path("custom/chroma")
    assert settings.milvus_uri == "http://milvus.local:19530"
    assert settings.embedding_model == "text-embedding-3-large"
    assert settings.embedding_device == "cuda"
    assert settings.top_k == 9
    assert settings.retrieval_mode == "semantic"
    assert settings.hybrid_alpha == 0.4
    assert settings.bm25_k1 == 1.2
    assert settings.bm25_b == 0.66
    assert settings.reranker_enabled is True
    assert settings.reranker_model == "my-reranker"
    assert settings.hyde_enabled is True
    assert settings.multimodal_enabled is False
    assert settings.image_index_path == Path("custom/images/index.jsonl")
    assert settings.image_embedding_model == "custom-clip"
    assert settings.image_top_k == 7
    assert settings.image_score_weight == 0.42


def test_app_settings_reads_graph_rag_env_aliases(monkeypatch) -> None:
    monkeypatch.setenv("GRAPH_RETRIEVAL_ENABLED", "false")
    monkeypatch.setenv("GRAPH_COMMUNITY_ALGORITHM", "leiden")
    monkeypatch.setenv("GRAPH_RETRIEVAL_TOP_K", "9")

    settings = AppSettings()

    assert settings.graph_retrieval_enabled is False
    assert settings.graph_community_algorithm == "leiden"
    assert settings.graph_retrieval_top_k == 9


def test_runtime_resolves_relative_paths_from_project_root() -> None:
    settings = AppSettings(
        project_root=Path("/tmp/sib"),
        data_dir=Path("data/raw"),
        processed_dir=Path("data/processed"),
        chroma_dir=Path("vector_store/chroma"),
        image_index_path=Path("data/images/index.jsonl"),
    )

    runtime = RetrievalRuntimeSettings.from_app_settings(settings)

    assert runtime.project_root == Path("/tmp/sib")
    assert runtime.data_dir == Path("/tmp/sib/data/raw")
    assert runtime.processed_dir == Path("/tmp/sib/data/processed")
    assert runtime.chroma_dir == Path("/tmp/sib/vector_store/chroma")
    assert runtime.image_index_path == Path("/tmp/sib/data/images/index.jsonl")


def test_runtime_preserves_absolute_paths() -> None:
    settings = AppSettings(
        project_root=Path("/tmp/sib"),
        data_dir=Path("/opt/data/raw"),
        processed_dir=Path("/opt/data/processed"),
        chroma_dir=Path("/var/lib/chroma"),
        image_index_path=Path("/opt/image/index.jsonl"),
    )

    runtime = RetrievalRuntimeSettings.from_app_settings(settings)

    assert runtime.data_dir == Path("/opt/data/raw")
    assert runtime.processed_dir == Path("/opt/data/processed")
    assert runtime.chroma_dir == Path("/var/lib/chroma")
    assert runtime.image_index_path == Path("/opt/image/index.jsonl")


def test_runtime_includes_multimodal_fields() -> None:
    settings = AppSettings(
        _env_file=None,
        multimodal_enabled=False,
        image_embedding_model="clip-v2",
        image_top_k=6,
        image_score_weight=0.5,
    )

    runtime = RetrievalRuntimeSettings.from_app_settings(settings)

    assert runtime.multimodal_enabled is False
    assert runtime.image_embedding_model == "clip-v2"
    assert runtime.image_top_k == 6
    assert runtime.image_score_weight == 0.5


def test_runtime_includes_graph_rag_fields() -> None:
    settings = AppSettings(
        project_root=Path("/tmp/sib"),
        graph_retrieval_enabled=True,
        graph_community_algorithm="louvain",
        graph_retrieval_top_k=6,
    )

    runtime = RetrievalRuntimeSettings.from_app_settings(settings)

    assert runtime.graph_retrieval_enabled is True
    assert runtime.graph_community_algorithm == "louvain"
    assert runtime.graph_retrieval_top_k == 6


def test_runtime_graph_rag_fields_have_backward_compatible_defaults() -> None:
    fields = RetrievalRuntimeSettings.__dataclass_fields__

    assert fields["graph_retrieval_enabled"].default is True
    assert fields["graph_community_algorithm"].default == "louvain"
    assert fields["graph_retrieval_top_k"].default == 5


def test_app_settings_rejects_non_positive_graph_retrieval_top_k() -> None:
    with pytest.raises(ValidationError):
        AppSettings(graph_retrieval_top_k=0)


def test_runtime_settings_is_frozen_and_slots_based() -> None:
    runtime = RetrievalRuntimeSettings.from_app_settings(AppSettings())

    with pytest.raises(FrozenInstanceError):
        runtime.top_k = 10

    with pytest.raises((AttributeError, TypeError, FrozenInstanceError)):
        runtime.extra = "not-allowed"
