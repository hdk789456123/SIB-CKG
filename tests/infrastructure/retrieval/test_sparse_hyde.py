from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from langchain_core.documents import Document

from backend.config.settings import AppSettings
from backend.domain.query_intent import is_quantitative_query
from backend.infrastructure.retrieval import sparse as sparse_module
from backend.infrastructure.retrieval.hyde import expand_query_with_hyde
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.retrieval.sparse import (
    SparseIndex,
    build_sparse_index_file,
    load_sparse_vectors,
    score_sparse,
    search_sparse_candidates,
    sparse_enabled,
)


class FakeEncoder:
    """Token-overlap 'weights' so tests never load bge-m3."""

    def __init__(self) -> None:
        self.calls = 0

    def encode(self, texts):  # type: ignore[no-untyped-def]
        self.calls += 1
        return [{token: 1.0 for token in text.lower().split()} for text in texts]


DOCS = [Document(page_content="p2 layered oxide cycling"), Document(page_content="nasicon rate capability")]


def test_score_and_search_rank_by_weight_overlap() -> None:
    assert score_sparse({"a": 2.0, "b": 1.0}, {"a": 0.5, "c": 9.0}) == 1.0
    index = SparseIndex(DOCS, FakeEncoder().encode([d.page_content for d in DOCS]), FakeEncoder())
    assert index.search("nasicon rate", top_k=1)[0] is DOCS[1]
    assert index.search("unrelated words", top_k=3) == [] and index.search("  ", top_k=3) == []


def test_index_file_round_trip_and_stale_detection(tmp_path: Path) -> None:
    chunks = tmp_path / "chunk_preview.jsonl"
    chunks.write_text("\n".join(json.dumps({"page_content": d.page_content, "metadata": {}}) for d in DOCS), encoding="utf-8")
    runtime = SimpleNamespace(processed_dir=tmp_path)
    encoder = FakeEncoder()
    assert search_sparse_candidates("nasicon", runtime, top_k=2, encoder=encoder) == []  # no index yet
    from backend.infrastructure.retrieval.loader import load_chunk_documents

    documents = load_chunk_documents(chunks)
    assert build_sparse_index_file(documents, encoder, tmp_path / "sparse_index.jsonl") == len(documents)
    assert len(load_sparse_vectors(tmp_path / "sparse_index.jsonl")) == len(documents)
    sparse_module._INDEX_CACHE.clear()
    found = search_sparse_candidates("nasicon", runtime, top_k=2, encoder=encoder)  # type: ignore[arg-type]
    assert [d.page_content for d in found] == ["nasicon rate capability"]
    # chunk file grows after the index was built -> index rejected, caller falls back
    chunks.write_text(chunks.read_text(encoding="utf-8") + "\n" + json.dumps({"page_content": "x", "metadata": {}}), encoding="utf-8")
    sparse_module._INDEX_CACHE.clear()
    assert search_sparse_candidates("nasicon", runtime, top_k=2, encoder=encoder) == []  # type: ignore[arg-type]


def test_hybrid_adds_m3_channel_only_when_enabled(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from backend.infrastructure.retrieval import hybrid

    monkeypatch.setattr(hybrid, "search_dense_candidates", lambda *a, **k: [])
    monkeypatch.setattr(hybrid, "search_bm25_candidates", lambda *a, **k: [])
    monkeypatch.setattr(hybrid, "search_sparse_candidates", lambda *a, **k: [DOCS[0]])
    runtime = SimpleNamespace(hybrid_alpha=0.6)
    monkeypatch.delenv("BGE_SPARSE_ENABLED", raising=False)
    assert hybrid.search_hybrid_candidates(query="q", dense_query="q", runtime=runtime, top_k=3) == []  # type: ignore[arg-type]
    monkeypatch.setenv("BGE_SPARSE_ENABLED", "1")
    result = hybrid.search_hybrid_candidates(query="q", dense_query="q", runtime=runtime, top_k=3)  # type: ignore[arg-type]
    assert result[0].metadata["retrieval_channel"] == "m3sparse"


def test_quantitative_queries_skip_hyde(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    settings = SimpleNamespace(hyde_enabled=True, chat_primary_provider="openai", chat_primary_model="m",
                               openai_api_key="k", openai_base_url="")
    called = []
    monkeypatch.setattr("backend.infrastructure.retrieval.hyde.init_chat_model", lambda **k: called.append(k))
    query = "Which cathodes deliver more than 150 mAh/g at 1C?"
    assert is_quantitative_query(query) and expand_query_with_hyde(query, settings) == query  # type: ignore[arg-type]
    assert called == []


def test_dotenv_sparse_flag_reaches_runtime_and_hybrid_without_loading_model(tmp_path: Path, monkeypatch) -> None:
    from backend.infrastructure.retrieval import hybrid

    monkeypatch.delenv("BGE_SPARSE_ENABLED", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("BGE_SPARSE_ENABLED=true\n", encoding="utf-8")
    runtime = RetrievalRuntimeSettings.from_app_settings(AppSettings(_env_file=env_file))
    monkeypatch.setattr(hybrid, "search_dense_candidates", lambda *a, **k: [])
    monkeypatch.setattr(hybrid, "search_bm25_candidates", lambda *a, **k: [])
    monkeypatch.setattr(hybrid, "search_sparse_candidates", lambda *a, **k: [DOCS[0]])
    assert runtime.bge_sparse_enabled is True
    result = hybrid.search_hybrid_candidates(query="q", dense_query="q", runtime=runtime, top_k=3)
    assert result[0].metadata["retrieval_channel"] == "m3sparse"


def test_sparse_flag_environment_overrides_dotenv_and_runtime_is_authoritative(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("BGE_SPARSE_ENABLED=true\n", encoding="utf-8")
    monkeypatch.setenv("BGE_SPARSE_ENABLED", "false")
    runtime = RetrievalRuntimeSettings.from_app_settings(AppSettings(_env_file=env_file))
    assert runtime.bge_sparse_enabled is False
    monkeypatch.setenv("BGE_SPARSE_ENABLED", "1")
    assert sparse_enabled(runtime) is False  # no rereading a changed process environment
    assert sparse_enabled() is True  # legacy no-runtime callers keep their environment flag


def test_sparse_runtime_default_is_off(monkeypatch) -> None:
    monkeypatch.delenv("BGE_SPARSE_ENABLED", raising=False)
    runtime = RetrievalRuntimeSettings.from_app_settings(AppSettings(_env_file=None))
    assert runtime.bge_sparse_enabled is False
    assert sparse_enabled(runtime) is False
