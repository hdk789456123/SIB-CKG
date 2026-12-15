from __future__ import annotations

from dataclasses import replace

import pytest
from langchain_core.documents import Document

from backend.infrastructure.retrieval.hyde import expand_query_with_hyde
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.retrieval.search import search_text_documents


def _runtime(
    *,
    hyde_enabled: bool = True,
    provider: str = "openai",
    model: str = "gpt-4.1-mini",
    hyde_model: str = "",
    hyde_provider: str = "",
) -> RetrievalRuntimeSettings:
    from pathlib import Path

    return RetrievalRuntimeSettings(
        project_root=Path("/tmp/sib"),
        data_dir=Path("/tmp/sib/data/raw"),
        processed_dir=Path("/tmp/sib/data/processed"),
        vector_backend="chroma",
        collection_name="test",
        chroma_dir=Path("/tmp/sib/chroma"),
        milvus_uri="http://localhost:19530",
        embedding_provider="huggingface",
        embedding_model="BAAI/bge-m3",
        embedding_device="cpu",
        top_k=4,
        retrieval_mode="hybrid",
        hybrid_alpha=0.6,
        bm25_k1=1.5,
        bm25_b=0.75,
        multimodal_enabled=True,
        image_index_path=Path("/tmp/sib/data/processed/image_index.jsonl"),
        image_embedding_provider="huggingface",
        image_embedding_model="OFA-Sys/chinese-clip-vit-base-patch16",
        image_top_k=2,
        image_score_weight=0.35,
        reranker_enabled=False,
        reranker_provider="huggingface",
        reranker_model="BAAI/bge-reranker-v2-m3",
        hyde_enabled=hyde_enabled,
        openai_api_key="test-key",
        openai_base_url="",
        chat_primary_provider=provider,
        chat_primary_model=model,
        hyde_provider=hyde_provider,
        hyde_model=hyde_model,
        vision_primary_provider="none",
        vision_primary_model="",
    )


def test_expand_query_with_hyde_returns_original_when_disabled() -> None:
    query = "capacity over 200"

    expanded = expand_query_with_hyde(query, _runtime(hyde_enabled=False))

    assert expanded == query


def test_expand_query_with_hyde_returns_original_when_provider_not_configured() -> None:
    query = "capacity over 200"

    expanded = expand_query_with_hyde(query, _runtime(provider="", model=""))

    assert expanded == query


def test_expand_query_with_hyde_returns_original_on_any_failure(monkeypatch) -> None:
    query = "capacity over 200"

    def _raise(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("backend.infrastructure.retrieval.hyde.init_chat_model", _raise)

    expanded = expand_query_with_hyde(query, _runtime())

    assert expanded == query


def test_expand_query_with_hyde_prefers_dedicated_hyde_model_over_primary(monkeypatch) -> None:
    """HyDE only needs vocabulary, so it must not spend the primary (flag-ship) model."""
    observed: dict[str, object] = {}

    class _Response:
        content = "Hypothetical sodium cathode answer."

    class _Model:
        def invoke(self, prompt: str):
            return _Response()

    def _capture(*args, **kwargs):
        observed["model"] = kwargs.get("model", args[0] if args else None)
        return _Model()

    monkeypatch.setattr("backend.infrastructure.retrieval.hyde.init_chat_model", _capture)

    runtime = _runtime(model="qwen4-max", hyde_model="qwen3.8-flash")
    expand_query_with_hyde("capacity over 200", runtime)

    assert observed["model"] == "qwen3.8-flash"


def test_expand_query_with_hyde_falls_back_to_primary_when_hyde_model_unset(monkeypatch) -> None:
    observed: dict[str, object] = {}

    class _Model:
        def invoke(self, prompt: str):
            class _Response:
                content = "answer"

            return _Response()

    def _capture(*args, **kwargs):
        observed["model"] = kwargs.get("model", args[0] if args else None)
        return _Model()

    monkeypatch.setattr("backend.infrastructure.retrieval.hyde.init_chat_model", _capture)

    expand_query_with_hyde("capacity over 200", _runtime(model="qwen4-max"))

    assert observed["model"] == "qwen4-max"


def test_expand_query_with_hyde_returns_model_output_on_success(monkeypatch) -> None:
    query = "capacity over 200"

    class _Response:
        content = "Hypothetical sodium cathode answer."

    class _Model:
        def invoke(self, prompt: str):
            return _Response()

    monkeypatch.setattr(
        "backend.infrastructure.retrieval.hyde.init_chat_model",
        lambda *args, **kwargs: _Model(),
    )

    expanded = expand_query_with_hyde(query, _runtime())

    assert expanded == "Hypothetical sodium cathode answer."


def test_search_text_documents_applies_hyde_only_to_dense_leg(monkeypatch) -> None:
    runtime = replace(_runtime(), hyde_enabled=True)
    observed: dict[str, object] = {}

    monkeypatch.setattr(
        "backend.infrastructure.retrieval.search.expand_query_with_hyde",
        lambda query, settings: "expanded-hypothesis",
    )

    def fake_dense(query: str, runtime_settings: RetrievalRuntimeSettings, *, top_k: int):
        observed["dense_query"] = query
        return [Document(page_content="dense", metadata={"modality": "text", "retrieval_channel": "dense"})]

    monkeypatch.setattr("backend.infrastructure.retrieval.search.search_dense_candidates", fake_dense)

    docs = search_text_documents("capacity > 200", runtime, top_k=1, mode="dense")

    assert observed == {"dense_query": "expanded-hypothesis"}
    assert [doc.page_content for doc in docs] == ["dense"]


def test_search_text_documents_keeps_original_query_for_bm25_even_when_hyde_enabled(monkeypatch) -> None:
    runtime = replace(_runtime(), hyde_enabled=True)
    observed: dict[str, object] = {}

    monkeypatch.setattr(
        "backend.infrastructure.retrieval.search.expand_query_with_hyde",
        lambda query, settings: pytest.fail("HyDE must not run for pure bm25 mode"),
    )

    def fake_bm25(query: str, runtime_settings: RetrievalRuntimeSettings, *, top_k: int):
        observed["bm25_query"] = query
        return [Document(page_content="bm25", metadata={"modality": "text", "retrieval_channel": "bm25"})]

    monkeypatch.setattr("backend.infrastructure.retrieval.search.search_bm25_candidates", fake_bm25)

    docs = search_text_documents("capacity > 200", runtime, top_k=1, mode="bm25")

    assert observed == {"bm25_query": "capacity > 200"}
    assert [doc.page_content for doc in docs] == ["bm25"]
