from __future__ import annotations

import importlib
import logging
import time
from pathlib import Path

import pytest
from langchain_core.documents import Document

import backend.infrastructure.retrieval.graph_retrieval as graph_retrieval_module
from backend.infrastructure.retrieval.graph_retrieval import retrieve_graph_context
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.workflows.research.contracts import GraphRAGContext


def _runtime(project_root: Path, *, graph_retrieval_enabled: bool) -> RetrievalRuntimeSettings:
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
        top_k=4,
        retrieval_mode="hybrid",
        hybrid_alpha=0.6,
        bm25_k1=1.5,
        bm25_b=0.75,
        reranker_enabled=False,
        reranker_provider="huggingface",
        reranker_model="BAAI/bge-reranker-v2-m3",
        hyde_enabled=False,
        multimodal_enabled=True,
        image_index_path=(project_root / "data/processed/image_index.jsonl").resolve(),
        image_embedding_provider="huggingface",
        image_embedding_model="OFA-Sys/chinese-clip-vit-base-patch16",
        image_top_k=2,
        image_score_weight=0.35,
        openai_api_key="",
        openai_base_url="",
        chat_primary_provider="none",
        chat_primary_model="",
        vision_primary_provider="",
        vision_primary_model="",
        graph_retrieval_enabled=graph_retrieval_enabled,
        graph_community_algorithm="louvain",
        graph_retrieval_top_k=4,
    )


def test_retrieve_graph_context_normalizes_native_payload(monkeypatch) -> None:
    runtime = _runtime(Path("/tmp/sib"), graph_retrieval_enabled=True)

    def fake_graph_rag_retrieve(
        query: str,
        *,
        extraction_path: Path,
        community_algorithm: str,
        top_k: int,
    ):
        assert query == "NASICON capacity"
        assert extraction_path == runtime.processed_dir / "extraction_preview.jsonl"
        assert community_algorithm == "louvain"
        assert top_k == 4
        return (
            [
                Document(page_content="知识图谱检索结果：\nNa3V2(PO4)3 --[has_property]--> 118 mAh g-1"),
                Document(page_content="相关材料社区概览：\n- 社区 #1: NASICON 材料容量稳定"),
            ],
            [" ", 1, "  Na3V2(PO4)3  ", "NASICON"],
            ["", None, "  社区 #1: NASICON 材料容量稳定  "],
        )

    monkeypatch.setattr(graph_retrieval_module, "graph_rag_retrieve", fake_graph_rag_retrieve, raising=False)

    assert retrieve_graph_context("NASICON capacity", runtime) == GraphRAGContext(
        entities=["Na3V2(PO4)3", "NASICON"],
        community_summaries=["社区 #1: NASICON 材料容量稳定"],
        graph_context="知识图谱检索结果：\nNa3V2(PO4)3 --[has_property]--> 118 mAh g-1\n\n相关材料社区概览：\n- 社区 #1: NASICON 材料容量稳定",
    )


def test_retrieve_graph_context_returns_none_when_disabled() -> None:
    runtime = _runtime(Path("/tmp/sib"), graph_retrieval_enabled=False)

    assert retrieve_graph_context("anything", runtime) is None


def test_retrieve_graph_context_returns_none_when_payload_empty_after_normalization(monkeypatch) -> None:
    runtime = _runtime(Path("/tmp/sib"), graph_retrieval_enabled=True)

    def fake_graph_rag_retrieve(
        query: str,
        *,
        extraction_path: Path,
        community_algorithm: str,
        top_k: int,
    ):
        assert query == "anything"
        assert extraction_path == runtime.processed_dir / "extraction_preview.jsonl"
        assert community_algorithm == "louvain"
        assert top_k == 4
        return (
            [Document(page_content=" "), Document(page_content="\n\t")],
            [None, "", "  ", 123],
            [None, "\t", 456],
        )

    monkeypatch.setattr(graph_retrieval_module, "graph_rag_retrieve", fake_graph_rag_retrieve, raising=False)

    assert retrieve_graph_context("anything", runtime) is None


def test_retrieve_graph_context_swallows_native_failures_and_logs_warning(monkeypatch, caplog) -> None:
    runtime = _runtime(Path("/tmp/sib"), graph_retrieval_enabled=True)

    def raise_graph_error(*args, **kwargs):
        raise RuntimeError("graph failed")

    monkeypatch.setattr(graph_retrieval_module, "graph_rag_retrieve", raise_graph_error, raising=False)

    with caplog.at_level(logging.WARNING):
        assert retrieve_graph_context("anything", runtime) is None

    assert any(
        record.levelno == logging.WARNING and record.getMessage() == "GraphRAG retrieval failed"
        for record in caplog.records
    )


def test_retrieve_graph_context_tolerates_none_entities_or_summaries(monkeypatch) -> None:
    runtime = _runtime(Path("/tmp/sib"), graph_retrieval_enabled=True)

    def fake_graph_rag_retrieve(
        query: str,
        *,
        extraction_path: Path,
        community_algorithm: str,
        top_k: int,
    ):
        assert query == "NASICON capacity"
        assert extraction_path == runtime.processed_dir / "extraction_preview.jsonl"
        assert community_algorithm == "louvain"
        assert top_k == 4
        return (
            [Document(page_content="知识图谱检索结果：\nNa3V2(PO4)3")],
            None,
            ["  社区 #1: NASICON 材料容量稳定  "],
        )

    monkeypatch.setattr(graph_retrieval_module, "graph_rag_retrieve", fake_graph_rag_retrieve, raising=False)

    assert retrieve_graph_context("NASICON capacity", runtime) == GraphRAGContext(
        entities=[],
        community_summaries=["社区 #1: NASICON 材料容量稳定"],
        graph_context="知识图谱检索结果：\nNa3V2(PO4)3",
    )


def test_graph_rag_context_is_empty_ignores_whitespace_entries() -> None:
    payload = GraphRAGContext(
        entities=["   "],
        community_summaries=["\t"],
        graph_context=" \n ",
    )

    assert payload.is_empty() is True


def test_native_graph_rag_retrieve_builds_context_from_backend_graph(tmp_path: Path, monkeypatch) -> None:
    try:
        retrieval_module = importlib.import_module("backend.infrastructure.graph.retrieval")
    except ModuleNotFoundError as exc:  # pragma: no cover - RED path before implementation
        pytest.fail(f"backend-native graph retrieval module missing: {exc}")

    extraction_path = tmp_path / "extraction_preview.jsonl"
    extraction_path.write_text(
        "\n".join(
            [
                '{"material": "Na3V2(PO4)3", "source_name": "Paper A", "cathode_family": "NASICON", "max_capacity_mAh_g": 118}',
                '{"material": "NaFePO4", "source_name": "Paper B", "cathode_family": "Polyanion", "max_capacity_mAh_g": 142}',
            ]
        ),
        encoding="utf-8",
    )

    def fake_detect_communities(graph, algorithm: str = "louvain"):
        assert algorithm == "louvain"
        return {
            0: [
                "Na3V2(PO4)3",
                "Paper A",
                "family::NASICON",
                "Na3V2(PO4)3__max_capacity_mAh_g",
            ],
            1: [
                "NaFePO4",
                "Paper B",
                "family::Polyanion",
                "NaFePO4__max_capacity_mAh_g",
            ],
        }

    monkeypatch.setattr(retrieval_module, "detect_communities", fake_detect_communities)
    retrieval_module._load_graph_and_communities.cache_clear()

    try:
        documents, entities, community_summaries = retrieval_module.graph_rag_retrieve(
            "Compare NASICON Na3V2(PO4)3 capacity",
            extraction_path=extraction_path,
            community_algorithm="louvain",
            top_k=4,
        )
    finally:
        retrieval_module._load_graph_and_communities.cache_clear()

    assert len(documents) == 2
    assert set(entities) >= {"Na3V2(PO4)3", "NASICON"}
    assert any("Na3V2(PO4)3 --[has_property]--> 容量(mAh/g): 118.0" in document.page_content for document in documents)
    assert any("社区 #0" in summary and "Na3V2(PO4)3" in summary for summary in community_summaries)


def test_native_graph_rag_retrieve_returns_empty_payload_when_preview_missing(tmp_path: Path) -> None:
    try:
        retrieval_module = importlib.import_module("backend.infrastructure.graph.retrieval")
    except ModuleNotFoundError as exc:  # pragma: no cover - RED path before implementation
        pytest.fail(f"backend-native graph retrieval module missing: {exc}")

    documents, entities, community_summaries = retrieval_module.graph_rag_retrieve(
        "anything",
        extraction_path=tmp_path / "missing.jsonl",
        community_algorithm="louvain",
        top_k=4,
    )

    assert documents == []
    assert entities == []
    assert community_summaries == []


def test_native_graph_rag_retrieve_refreshes_when_extraction_preview_changes(tmp_path: Path) -> None:
    retrieval_module = importlib.import_module("backend.infrastructure.graph.retrieval")

    extraction_path = tmp_path / "extraction_preview.jsonl"
    extraction_path.write_text(
        '{"material": "Na3V2(PO4)3", "source_name": "Paper A", "cathode_family": "NASICON", "max_capacity_mAh_g": 118}\n',
        encoding="utf-8",
    )
    retrieval_module._load_graph_and_communities.cache_clear()

    try:
        first_documents, first_entities, _ = retrieval_module.graph_rag_retrieve(
            "Na3V2(PO4)3 capacity",
            extraction_path=extraction_path,
            community_algorithm="louvain",
            top_k=4,
        )

        time.sleep(0.02)
        extraction_path.write_text(
            '{"material": "layered oxide", "source_name": "Paper B", "cathode_family": "Layered Oxide", "max_capacity_mAh_g": 160}\n',
            encoding="utf-8",
        )

        second_documents, second_entities, _ = retrieval_module.graph_rag_retrieve(
            "layered oxide capacity",
            extraction_path=extraction_path,
            community_algorithm="louvain",
            top_k=4,
        )
    finally:
        retrieval_module._load_graph_and_communities.cache_clear()

    assert first_documents
    assert "Na3V2(PO4)3" in first_entities
    assert second_documents
    assert "layered oxide" in second_entities
    assert all("Na3V2(PO4)3" not in document.page_content for document in second_documents)


def test_native_graph_rag_retrieve_emits_relation_context_for_family_only_queries(tmp_path: Path) -> None:
    retrieval_module = importlib.import_module("backend.infrastructure.graph.retrieval")

    extraction_path = tmp_path / "extraction_preview.jsonl"
    extraction_path.write_text(
        '{"material": "Na3V2(PO4)3", "source_name": "Paper A", "cathode_family": "NASICON", "max_capacity_mAh_g": 118}\n',
        encoding="utf-8",
    )
    retrieval_module._load_graph_and_communities.cache_clear()

    try:
        documents, entities, _ = retrieval_module.graph_rag_retrieve(
            "NASICON materials",
            extraction_path=extraction_path,
            community_algorithm="louvain",
            top_k=4,
        )
    finally:
        retrieval_module._load_graph_and_communities.cache_clear()

    assert "NASICON" in entities
    assert any(entity in {"polyanionic compound", "NASICON"} for entity in entities)
    assert documents
    assert "Na3V2(PO4)3 --[belongs_to_family]--> NASICON" in documents[0].page_content


def test_native_graph_rag_retrieve_emits_relation_context_for_source_only_queries(tmp_path: Path) -> None:
    retrieval_module = importlib.import_module("backend.infrastructure.graph.retrieval")

    extraction_path = tmp_path / "extraction_preview.jsonl"
    extraction_path.write_text(
        '{"material": "Na3V2(PO4)3", "source_name": "Paper A", "cathode_family": "NASICON", "max_capacity_mAh_g": 118}\n',
        encoding="utf-8",
    )
    retrieval_module._load_graph_and_communities.cache_clear()

    try:
        documents, entities, _ = retrieval_module.graph_rag_retrieve(
            "Paper A",
            extraction_path=extraction_path,
            community_algorithm="louvain",
            top_k=4,
        )
    finally:
        retrieval_module._load_graph_and_communities.cache_clear()

    assert entities == ["Paper A"]
    assert documents
    assert "Na3V2(PO4)3 --[reported_in]--> Paper A" in documents[0].page_content


def test_native_graph_rag_retrieve_emits_relation_context_for_property_only_queries(tmp_path: Path) -> None:
    retrieval_module = importlib.import_module("backend.infrastructure.graph.retrieval")

    extraction_path = tmp_path / "extraction_preview.jsonl"
    extraction_path.write_text(
        '{"material": "Na3V2(PO4)3", "source_name": "Paper A", "cathode_family": "NASICON", "max_capacity_mAh_g": 118}\n',
        encoding="utf-8",
    )
    retrieval_module._load_graph_and_communities.cache_clear()

    try:
        documents, entities, _ = retrieval_module.graph_rag_retrieve(
            "容量(mAh/g): 118.0",
            extraction_path=extraction_path,
            community_algorithm="louvain",
            top_k=4,
        )
    finally:
        retrieval_module._load_graph_and_communities.cache_clear()

    assert entities == ["容量(mAh/g): 118.0"]
    assert documents
    assert "Na3V2(PO4)3 --[has_property]--> 容量(mAh/g): 118.0" in documents[0].page_content


def test_native_graph_rag_retrieve_emits_material_family_property_evidence_chain(tmp_path: Path) -> None:
    retrieval_module = importlib.import_module("backend.infrastructure.graph.retrieval")

    extraction_path = tmp_path / "extraction_preview.jsonl"
    extraction_path.write_text(
        '{"material": "Na3V2(PO4)3", "source_name": "Paper A", "cathode_family": "NASICON", "max_capacity_mAh_g": 118}\n',
        encoding="utf-8",
    )
    retrieval_module._load_graph_and_communities.cache_clear()

    try:
        documents, entities, community_summaries = retrieval_module.graph_rag_retrieve(
            "NASICON evidence Na3V2(PO4)3",
            extraction_path=extraction_path,
            community_algorithm="louvain",
            top_k=4,
        )
    finally:
        retrieval_module._load_graph_and_communities.cache_clear()

    assert documents
    assert any(entity in {"NASICON", "polyanionic compound"} for entity in entities)
    assert "Na3V2(PO4)3" in entities
    content = documents[0].page_content
    assert "Na3V2(PO4)3 --[belongs_to_family]--> NASICON" in content
    assert "Na3V2(PO4)3 --[has_property]--> 容量(mAh/g): 118.0" in content
    assert "Na3V2(PO4)3 --[reported_in]--> Paper A" in content
    assert "Paper A --[has_evidence]--> Evidence" in content
    assert any("材料 [" in summary and "体系 [" in summary and "性能 [" in summary and "证据 [" in summary for summary in community_summaries)


def test_native_graph_rag_retrieve_keeps_multiple_evidence_edges_for_same_source(tmp_path: Path) -> None:
    retrieval_module = importlib.import_module("backend.infrastructure.graph.retrieval")

    extraction_path = tmp_path / "extraction_preview.jsonl"
    extraction_path.write_text(
        "\n".join(
            [
                '{"material": "Na3V2(PO4)3", "source_name": "Paper A", "cathode_family": "NASICON", "page": 1, "max_capacity_mAh_g": 118}',
                '{"material": "Na3V2(PO4)3", "source_name": "Paper A", "cathode_family": "NASICON", "page": 2, "max_capacity_mAh_g": 119}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    retrieval_module._load_graph_and_communities.cache_clear()

    try:
        documents, _, _ = retrieval_module.graph_rag_retrieve(
            "Paper A",
            extraction_path=extraction_path,
            community_algorithm="louvain",
            top_k=4,
        )
    finally:
        retrieval_module._load_graph_and_communities.cache_clear()

    assert documents
    content = documents[0].page_content
    assert "--[has_evidence]--> Evidence[page=1]" in content
    assert "--[has_evidence]--> Evidence[page=2]" in content
    assert content.count("--[has_evidence]-->") >= 4
