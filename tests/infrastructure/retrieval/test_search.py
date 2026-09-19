from __future__ import annotations

import json
import os
from dataclasses import replace
from pathlib import Path

import pytest
from langchain_core.documents import Document

import backend.infrastructure.retrieval.search as retrieval_search_module
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.retrieval.search import (
    search_equation_documents,
    search_figure_documents,
    search_image_documents,
    search_table_documents,
    search_text_documents,
)


def _runtime(project_root: Path) -> RetrievalRuntimeSettings:
    return RetrievalRuntimeSettings(
        project_root=project_root,
        data_dir=(project_root / "data/raw").resolve(),
        processed_dir=(project_root / "data/processed").resolve(),
        vector_backend="chroma",
        collection_name="sib_ckg_cathode_kg",
        chroma_dir=(project_root / "vector_store/chroma").resolve(),
        milvus_uri="http://localhost:19530",
        embedding_provider="huggingface",
        embedding_model="BAAI/bge-m3",
        embedding_device="cpu",
        top_k=8,
        retrieval_mode="bm25",
        hybrid_alpha=0.6,
        bm25_k1=1.5,
        bm25_b=0.75,
        multimodal_enabled=True,
        image_index_path=(project_root / "data/processed/image_index.jsonl").resolve(),
        image_embedding_provider="huggingface",
        image_embedding_model="OFA-Sys/chinese-clip-vit-base-patch16",
        image_top_k=2,
        image_score_weight=0.35,
        reranker_enabled=False,
        reranker_provider="huggingface",
        reranker_model="BAAI/bge-reranker-v2-m3",
        hyde_enabled=False,
        openai_api_key="",
        openai_base_url="",
        chat_primary_provider="none",
        chat_primary_model="",
        vision_primary_provider="none",
        vision_primary_model="",
    )


def _write_jsonl(path: Path, rows: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(rows), encoding="utf-8")


def _install_chunk_candidate_stub(
    monkeypatch: pytest.MonkeyPatch,
    *,
    documents: list[Document],
) -> dict[str, object]:
    captured: dict[str, object] = {}

    def fake_search_chunk_candidates(
        query: str,
        runtime_settings: RetrievalRuntimeSettings,
        top_k: int,
    ) -> list[Document]:
        captured["query"] = query
        captured["runtime"] = runtime_settings
        captured["top_k"] = top_k
        return documents

    monkeypatch.setattr(
        retrieval_search_module,
        "search_bm25_candidates",
        lambda query, runtime_settings, *, top_k: fake_search_chunk_candidates(query, runtime_settings, top_k),
    )
    return captured


def test_search_text_documents_filters_native_candidates_by_modality(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _runtime(tmp_path)
    captured = _install_chunk_candidate_stub(
        monkeypatch,
        documents=[
            Document(page_content="text-1", metadata={"modality": "text"}),
            Document(page_content="table-1", metadata={"modality": "table"}),
            Document(page_content="text-2", metadata={"modality": "text"}),
            Document(page_content="text-3", metadata={"modality": "text"}),
        ],
    )

    docs = search_text_documents("needle", runtime, top_k=2)

    assert captured["query"] == "needle"
    assert captured["runtime"] == runtime
    assert isinstance(captured["top_k"], int)
    assert [doc.page_content for doc in docs] == ["text-1", "text-2"]


def test_search_text_documents_uses_dense_leg_when_mode_dense(monkeypatch, tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    captured: dict[str, object] = {}

    def fake_dense(query: str, runtime_settings: RetrievalRuntimeSettings, *, top_k: int):
        captured["dense_query"] = query
        captured["dense_top_k"] = top_k
        return [
            Document(page_content="dense-1", metadata={"modality": "text", "retrieval_channel": "dense"}),
            Document(page_content="dense-2", metadata={"modality": "text", "retrieval_channel": "dense"}),
        ]

    monkeypatch.setattr(retrieval_search_module, "search_dense_candidates", fake_dense)
    monkeypatch.setattr(
        retrieval_search_module,
        "search_bm25_candidates",
        lambda *args, **kwargs: pytest.fail("bm25 leg must not run for mode=dense"),
    )
    monkeypatch.setattr(
        retrieval_search_module,
        "search_hybrid_candidates",
        lambda *args, **kwargs: pytest.fail("hybrid leg must not run for mode=dense"),
    )

    docs = search_text_documents("needle", runtime, top_k=2, mode="dense")

    assert captured == {"dense_query": "needle", "dense_top_k": 8}
    assert [doc.page_content for doc in docs] == ["dense-1", "dense-2"]


def test_search_text_documents_fuses_dense_and_bm25_when_mode_hybrid(monkeypatch, tmp_path: Path) -> None:
    runtime = _runtime(tmp_path)
    captured: dict[str, object] = {}

    def fake_hybrid(*, query: str, dense_query: str, runtime: RetrievalRuntimeSettings, top_k: int):
        captured["query"] = query
        captured["dense_query"] = dense_query
        captured["top_k"] = top_k
        return [
            Document(page_content="hybrid-text", metadata={"modality": "text", "retrieval_channel": "hybrid"}),
            Document(page_content="hybrid-table", metadata={"modality": "table", "retrieval_channel": "hybrid"}),
        ]

    monkeypatch.setattr(retrieval_search_module, "search_hybrid_candidates", fake_hybrid)
    monkeypatch.setattr(
        retrieval_search_module,
        "search_dense_candidates",
        lambda *args, **kwargs: pytest.fail("dense helper must be called through hybrid façade only"),
    )
    monkeypatch.setattr(
        retrieval_search_module,
        "search_bm25_candidates",
        lambda *args, **kwargs: pytest.fail("bm25 helper must be called through hybrid façade only"),
    )

    docs = search_text_documents("needle", runtime, top_k=1, mode="hybrid")

    assert captured == {"query": "needle", "dense_query": "needle", "top_k": 8}
    assert [doc.page_content for doc in docs] == ["hybrid-text"]


def test_search_table_documents_filters_native_candidates_by_modality(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _runtime(tmp_path)
    captured = _install_chunk_candidate_stub(
        monkeypatch,
        documents=[
            Document(page_content="text-1", metadata={"modality": "text"}),
            Document(page_content="table-1", metadata={"modality": "table"}),
            Document(page_content="table-2", metadata={"modality": "table"}),
            Document(page_content="table-3", metadata={"modality": "table"}),
        ],
    )

    docs = search_table_documents("needle", runtime, top_k=2)

    assert captured["query"] == "needle"
    assert captured["runtime"] == runtime
    assert isinstance(captured["top_k"], int)
    assert [doc.page_content for doc in docs] == ["table-1", "table-2"]


def test_search_figure_documents_filters_native_candidates_by_modality(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _runtime(tmp_path)
    captured = _install_chunk_candidate_stub(
        monkeypatch,
        documents=[
            Document(page_content="figure-1", metadata={"modality": "figure"}),
            Document(page_content="caption-1", metadata={"modality": "figure_caption"}),
            Document(page_content="group-1", metadata={"modality": "figure_group"}),
            Document(page_content="image-1", metadata={"modality": "image"}),
            Document(page_content="figure-2", metadata={"modality": "figure"}),
            Document(page_content="text-1", metadata={"modality": "text"}),
        ],
    )

    docs = search_figure_documents("needle", runtime, top_k=4)

    assert captured["query"] == "needle"
    assert captured["runtime"] == runtime
    assert isinstance(captured["top_k"], int)
    assert [doc.page_content for doc in docs] == ["figure-1", "caption-1", "group-1", "image-1"]


def test_search_equation_documents_filters_native_candidates_by_modality(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _runtime(tmp_path)
    captured = _install_chunk_candidate_stub(
        monkeypatch,
        documents=[
            Document(page_content="equation-1", metadata={"modality": "equation"}),
            Document(page_content="text-1", metadata={"modality": "text"}),
            Document(page_content="equation-2", metadata={"modality": "equation"}),
            Document(page_content="equation-3", metadata={"modality": "equation"}),
        ],
    )

    docs = search_equation_documents("needle", runtime, top_k=2)

    assert captured["query"] == "needle"
    assert captured["runtime"] == runtime
    assert isinstance(captured["top_k"], int)
    assert [doc.page_content for doc in docs] == ["equation-1", "equation-2"]


def test_search_image_documents_uses_native_image_records_helper(
    monkeypatch,
    tmp_path: Path,
) -> None:
    runtime = _runtime(tmp_path)
    captured: dict[str, object] = {}

    def fake_search_image_records(
        query: str,
        runtime_settings: RetrievalRuntimeSettings,
        top_k: int | None = None,
    ) -> list[Document]:
        captured["query"] = query
        captured["runtime"] = runtime_settings
        captured["top_k"] = top_k
        return [
            Document(page_content="img-1", metadata={"modality": "image"}),
            Document(page_content="img-2", metadata={"modality": "image"}),
            Document(page_content="img-3", metadata={"modality": "image"}),
        ]

    monkeypatch.setattr(
        retrieval_search_module,
        "search_image_records",
        fake_search_image_records,
    )

    docs = search_image_documents("needle", runtime, top_k=2)

    assert captured == {"query": "needle", "runtime": runtime, "top_k": 2}
    assert [doc.page_content for doc in docs] == ["img-1", "img-2"]


def test_load_chunk_documents_skips_blank_and_invalid_rows(tmp_path: Path) -> None:
    from backend.infrastructure.retrieval.loader import load_chunk_documents

    chunk_path = tmp_path / "data/processed/chunk_preview.jsonl"
    _write_jsonl(
        chunk_path,
        [
            json.dumps(
                {
                    "page_content": "text-a",
                    "metadata": {"modality": "text", "chunk_id": "c1"},
                }
            ),
            "",
            "{broken json",
            json.dumps(
                {
                    "page_content": "table-a",
                    "metadata": {"modality": "table", "chunk_id": "c2"},
                }
            ),
        ],
    )

    documents = load_chunk_documents(chunk_path)

    assert [doc.page_content for doc in documents] == ["text-a", "table-a"]
    assert [doc.metadata["chunk_id"] for doc in documents] == ["c1", "c2"]


def test_load_chunk_documents_invalidates_mtime_cache(tmp_path: Path) -> None:
    from backend.infrastructure.retrieval.loader import load_chunk_documents

    chunk_path = tmp_path / "data/processed/chunk_preview.jsonl"
    _write_jsonl(
        chunk_path,
        [
            json.dumps(
                {
                    "page_content": "text-a",
                    "metadata": {"modality": "text", "chunk_id": "c1"},
                }
            )
        ],
    )

    first = load_chunk_documents(chunk_path)

    _write_jsonl(
        chunk_path,
        [
            json.dumps(
                {
                    "page_content": "text-b",
                    "metadata": {"modality": "text", "chunk_id": "c2"},
                }
            )
        ],
    )
    stat = chunk_path.stat()
    os.utime(
        chunk_path,
        ns=(stat.st_atime_ns + 1_000_000_000, stat.st_mtime_ns + 1_000_000_000),
    )

    second = load_chunk_documents(chunk_path)

    assert [doc.page_content for doc in first] == ["text-a"]
    assert [doc.page_content for doc in second] == ["text-b"]
    assert [doc.metadata["chunk_id"] for doc in second] == ["c2"]


def test_load_image_records_returns_empty_list_for_missing_file(tmp_path: Path) -> None:
    from backend.infrastructure.retrieval.loader import load_image_records

    records = load_image_records(tmp_path / "missing.jsonl")

    assert records == []


def test_load_image_records_skips_blank_and_invalid_rows(tmp_path: Path) -> None:
    from backend.infrastructure.retrieval.loader import load_image_records

    image_path = tmp_path / "data/processed/image_index.jsonl"
    _write_jsonl(
        image_path,
        [
            json.dumps(
                {
                    "page_content": "fig-1",
                    "metadata": {"modality": "image", "source_name": "paper-a"},
                }
            ),
            "",
            "{broken json",
            json.dumps(
                {
                    "page_content": "fig-2",
                    "metadata": {"modality": "image", "source_name": "paper-b"},
                }
            ),
        ],
    )

    records = load_image_records(image_path)

    assert [record["page_content"] for record in records] == ["fig-1", "fig-2"]
    assert [record["metadata"]["source_name"] for record in records] == ["paper-a", "paper-b"]


def test_search_chunk_candidates_returns_documents_from_native_index(
    tmp_path: Path,
) -> None:
    from backend.infrastructure.retrieval.text_index import search_chunk_candidates

    runtime = _runtime(tmp_path)
    _write_jsonl(
        runtime.processed_dir / "chunk_preview.jsonl",
        [
            json.dumps(
                {
                    "page_content": "Unrelated appendix about separator geometry only",
                    "metadata": {"modality": "text", "chunk_id": "c0"},
                }
            ),
            json.dumps(
                {
                    "page_content": "NaFePO4 cathodecapacitytoken reaches 154 mAh/g",
                    "metadata": {"modality": "text", "chunk_id": "c1"},
                }
            ),
            json.dumps(
                {
                    "page_content": "Voltage plateau discussion with no capacity term",
                    "metadata": {"modality": "text", "chunk_id": "c2"},
                }
            ),
        ],
    )

    docs = search_chunk_candidates("cathodecapacitytoken", runtime, top_k=1)

    assert len(docs) == 1
    assert all(isinstance(doc, Document) for doc in docs)
    assert [doc.metadata["chunk_id"] for doc in docs] == ["c1"]
    assert "cathodecapacitytoken" in docs[0].page_content.lower()


def test_search_image_records_honors_runtime_top_k(tmp_path: Path) -> None:
    from backend.infrastructure.retrieval.image_index import search_image_records

    runtime = replace(_runtime(tmp_path), image_top_k=3)
    _write_jsonl(
        runtime.image_index_path,
        [
            json.dumps(
                {
                    "page_content": "fig-1",
                    "metadata": {"modality": "image", "source_name": "paper-a"},
                }
            ),
            json.dumps(
                {
                    "page_content": "fig-2",
                    "metadata": {"modality": "image", "source_name": "paper-b"},
                }
            ),
            json.dumps(
                {
                    "page_content": "fig-3",
                    "metadata": {"modality": "image", "source_name": "paper-c"},
                }
            ),
        ],
    )

    default_docs = search_image_records("needle", runtime)
    explicit_docs = search_image_records("needle", runtime, top_k=1)

    assert len(default_docs) == 3
    assert len(explicit_docs) == 1
    assert all(isinstance(doc, Document) for doc in default_docs)
    assert all(isinstance(doc, Document) for doc in explicit_docs)
