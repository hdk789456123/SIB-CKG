from __future__ import annotations

from pathlib import Path

from langchain_core.documents import Document

import backend.infrastructure.research.retrieval as retrieval_module
from backend.domain.chat import TaskType
from backend.domain.citation import Citation
from backend.infrastructure.research.planning import PlanSchema
from backend.infrastructure.research.retrieval import RetrievalService
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.workflows.research.contracts import GraphRAGContext


def _plan(task_type: TaskType) -> PlanSchema:
    return PlanSchema(
        task_type=task_type,
        sub_tasks=["检索", "汇总"],
        retrieval_focus=["table", "text"],
        expected_output_format="structured_summary",
        entities=[],
    )


def _runtime_settings(**overrides: object) -> RetrievalRuntimeSettings:
    values: dict[str, object] = {
        "project_root": Path("/tmp/sib"),
        "data_dir": Path("/tmp/sib/data/raw"),
        "processed_dir": Path("/tmp/sib/data/processed"),
        "vector_backend": "chroma",
        "collection_name": "papers",
        "chroma_dir": Path("/tmp/sib/vector_store/chroma"),
        "milvus_uri": "",
        "embedding_provider": "huggingface",
        "embedding_model": "embed",
        "embedding_device": "cpu",
        "top_k": 8,
        "retrieval_mode": "hybrid",
        "hybrid_alpha": 0.7,
        "bm25_k1": 1.5,
        "bm25_b": 0.75,
        "multimodal_enabled": True,
        "image_index_path": Path("/tmp/sib/data/processed/image_index.jsonl"),
        "image_embedding_provider": "huggingface",
        "image_embedding_model": "OFA-Sys/chinese-clip-vit-base-patch16",
        "image_top_k": 3,
        "image_score_weight": 0.35,
        "reranker_enabled": False,
        "reranker_provider": "huggingface",
        "reranker_model": "test-reranker",
        "hyde_enabled": False,
        "openai_api_key": "",
        "openai_base_url": "",
        "chat_primary_provider": "none",
        "chat_primary_model": "",
        "vision_primary_provider": "",
        "vision_primary_model": "",
    }
    values.update(overrides)
    return RetrievalRuntimeSettings(**values)


def test_retrieval_service_builds_citations_and_records_from_runtime_modules(monkeypatch) -> None:
    runtime = _runtime_settings()
    service = RetrievalService(runtime)
    docs = [
        Document(
            page_content="Hard carbon delivers 300 mAh g-1.",
            metadata={
                "modality": "text",
                "source_name": "paper-a",
                "section": "results",
                "chunk_id": "c1",
            },
        ),
        Document(
            page_content="Table row: retention 92%",
            metadata={
                "modality": "table",
                "source_name": "paper-a",
                "section": "table-1",
                "chunk_id": "c2",
            },
        ),
    ]

    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_text_documents",
        lambda query, runtime_settings, top_k=6, mode=None: docs[:1],
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_table_documents",
        lambda query, runtime_settings, top_k=5, mode=None: docs[1:],
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_figure_documents",
        lambda query, runtime_settings, top_k=4, mode=None: [],
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_equation_documents",
        lambda query, runtime_settings, top_k=3, mode=None: [],
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_image_documents",
        lambda query, runtime_settings, top_k=3, mode=None: [],
    )

    result = service.retrieve(query="总结 hard carbon 性能", plan=_plan(TaskType.SUMMARY))

    assert service._runtime_settings is runtime
    assert len(result.documents) == 2
    assert result.retrieved_by_tool["text"] == docs[:1]
    assert result.retrieved_by_tool["table"] == docs[1:]
    assert result.citations == [
        Citation(source_name="paper-a", section="table-1", modality="table"),
        Citation(source_name="paper-a", section="results", modality="text"),
    ]
    assert result.extracted_records


def test_retrieval_service_accepts_request_mode_handoff(monkeypatch) -> None:
    runtime = _runtime_settings(retrieval_mode="hybrid")
    service = RetrievalService(runtime)
    observed: dict[str, object] = {}

    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_text_documents",
        lambda query, runtime_settings, top_k=6, mode=None: [
            Document(
                page_content="dense-result",
                metadata={"modality": "text", "source_name": "paper-a", "chunk_id": "c1"},
            )
        ],
    )
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.retrieve_graph_context", lambda *args, **kwargs: None)
    monkeypatch.setattr(retrieval_module.logger, "debug", lambda message, mode: observed.setdefault("debug", message % mode))

    result = service.retrieve(query="What is hard carbon?", plan=_plan(TaskType.FACT_QA), mode="dense")

    assert [doc.page_content for doc in result.documents] == ["dense-result"]
    assert observed == {"debug": "RetrievalService.retrieve requested mode=dense"}


def test_retrieval_service_passes_mode_override_to_every_search_channel(monkeypatch) -> None:
    runtime = _runtime_settings(retrieval_mode="hybrid")
    service = RetrievalService(runtime)
    calls: list[tuple[str, str | None]] = []

    def _record(name: str, docs: list[Document]):
        def _inner(query: str, runtime_settings: RetrievalRuntimeSettings, top_k: int = 6, mode: str | None = None):
            calls.append((name, mode))
            return docs

        return _inner

    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_text_documents",
        _record(
            "text",
            [Document(page_content="dense-text", metadata={"modality": "text", "chunk_id": "t1", "retrieval_channel": "dense"})],
        ),
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_table_documents",
        _record(
            "table",
            [Document(page_content="dense-table", metadata={"modality": "table", "chunk_id": "tb1", "retrieval_channel": "dense"})],
        ),
    )
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", _record("figure", []))
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", _record("equation", []))
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", _record("image", []))
    monkeypatch.setattr("backend.infrastructure.research.retrieval.retrieve_graph_context", lambda *args, **kwargs: None)

    result = service.retrieve(query="Compare NaFePO4", plan=_plan(TaskType.COMPARISON), mode="dense")

    assert calls == [
        ("text", "dense"),
        ("table", "dense"),
        ("figure", "dense"),
        ("image", "dense"),
        ("equation", "dense"),
    ]
    assert {doc.metadata.get("retrieval_channel") for doc in result.documents} == {"dense"}


def test_retrieval_service_prioritizes_text_within_multimodal_when_focus_prefers_text(monkeypatch) -> None:
    runtime = _runtime_settings()
    service = RetrievalService(runtime)

    text_doc = Document(page_content="text-doc", metadata={"modality": "text", "chunk_id": "t1"})
    visual_doc = Document(page_content="visual-doc", metadata={"modality": "figure_caption", "chunk_id": "f1"})

    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_text_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.merge_multimodal_results",
        lambda **kwargs: [visual_doc, text_doc],
    )

    plan = PlanSchema(
        task_type=TaskType.FACT_QA,
        sub_tasks=["retrieve", "answer"],
        retrieval_focus=["text", "table", "figure"],
        expected_output_format="answer",
        entities=[],
    )

    result = service.retrieve(query="order test", plan=plan)

    assert [doc.page_content for doc in result.documents[:2]] == ["text-doc", "visual-doc"]


def test_retrieval_service_prioritizes_visual_within_multimodal_when_focus_prefers_figure(monkeypatch) -> None:
    runtime = _runtime_settings()
    service = RetrievalService(runtime)

    text_doc = Document(page_content="text-doc", metadata={"modality": "text", "chunk_id": "t1"})
    visual_doc = Document(page_content="visual-doc", metadata={"modality": "figure_caption", "chunk_id": "f1"})

    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_text_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.merge_multimodal_results",
        lambda **kwargs: [text_doc, visual_doc],
    )

    plan = PlanSchema(
        task_type=TaskType.FACT_QA,
        sub_tasks=["retrieve", "answer"],
        retrieval_focus=["figure", "table", "text"],
        expected_output_format="answer",
        entities=[],
    )

    result = service.retrieve(query="order test", plan=plan)

    assert [doc.page_content for doc in result.documents[:2]] == ["visual-doc", "text-doc"]


def test_retrieval_service_preserves_graph_rag_and_reranker_outputs(monkeypatch) -> None:
    runtime = _runtime_settings(reranker_enabled=True, reranker_model="test-reranker")
    service = RetrievalService(runtime)

    docs = [
        Document(page_content="text-1", metadata={"modality": "text", "chunk_id": "c1", "retrieval_channel": "hybrid"}),
        Document(page_content="text-2", metadata={"modality": "text", "chunk_id": "c2", "retrieval_channel": "hybrid"}),
    ]

    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_text_documents", lambda *args, **kwargs: docs)
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.retrieve_graph_context",
        lambda query, runtime_settings: GraphRAGContext(
            entities=["Na3V2(PO4)3"],
            community_summaries=["社区 #1: NASICON 材料容量稳定"],
            graph_context="知识图谱检索结果：Na3V2(PO4)3 --[has_property]--> 118 mAh g-1",
        ),
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.rerank_documents",
        lambda query, documents, model_name, top_k, provider, **kwargs: [
            Document(
                page_content=documents[1].page_content,
                metadata={**documents[1].metadata, "reranker_score": 0.91},
            ),
            Document(
                page_content=documents[0].page_content,
                metadata={**documents[0].metadata, "reranker_score": 0.73},
            ),
        ],
    )

    result = service.retrieve(query="NASICON capacity", plan=_plan(TaskType.FACT_QA), mode="hybrid")

    assert [doc.page_content for doc in result.documents] == ["text-2", "text-1"]
    assert result.documents[0].metadata["reranker_score"] == 0.91
    assert result.graph_rag is not None
    assert result.graph_rag.entities == ["Na3V2(PO4)3"]


def test_retrieval_service_applies_filter_then_rerank_and_normalizes_citations(monkeypatch) -> None:
    runtime = _runtime_settings(reranker_enabled=True, reranker_model="test-reranker")
    service = RetrievalService(runtime)

    text_docs = [
        Document(page_content=f"text-{i}", metadata={"source": "s", "chunk_id": f"t{i}"})
        for i in range(6)
    ]
    combined_docs = [
        Document(page_content=f"combined-{i}", metadata={"source": "s", "chunk_id": f"c{i}"})
        for i in range(11)
    ]
    filtered_docs = combined_docs[:9]
    reranked_docs = list(reversed(filtered_docs))

    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_text_documents",
        lambda query, runtime_settings, top_k=6, mode=None: text_docs,
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_table_documents",
        lambda query, runtime_settings, top_k=5, mode=None: [],
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_figure_documents",
        lambda query, runtime_settings, top_k=4, mode=None: [],
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_equation_documents",
        lambda query, runtime_settings, top_k=3, mode=None: [],
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_image_documents",
        lambda query, runtime_settings, top_k=3, mode=None: [],
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval._combine_documents",
        lambda groups, limit: combined_docs,
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.parse_filter_conditions",
        lambda query: [{"field": "max_capacity_mAh_g", "op": "gt", "value": 200.0}],
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.apply_metadata_filter",
        lambda documents, conditions: filtered_docs,
    )

    observed: dict[str, object] = {}

    def fake_rerank(
        query: str, documents, model_name: str, top_k: int, provider: str, device: str = ""
    ):
        observed["top_k"] = top_k
        observed["model_name"] = model_name
        observed["provider"] = provider
        observed["device"] = device
        observed["documents"] = documents
        return reranked_docs[:top_k]

    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.rerank_documents",
        fake_rerank,
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.build_citations",
        lambda documents: [
            Citation(source_name="paper-b", modality="text"),
            {"source_name": "paper-c", "modality": "table", "section": "tab-1"},
        ],
    )

    result = service.retrieve(query="capacity > 200", plan=_plan(TaskType.FACT_QA))

    assert observed["top_k"] == 8
    assert observed["model_name"] == "test-reranker"
    assert observed["provider"] == "huggingface"
    assert observed["device"] == service._runtime_settings.reranker_device
    assert observed["documents"] == filtered_docs
    assert len(result.documents) == 8
    assert result.documents == reranked_docs[:8]
    assert result.citations == [
        Citation(source_name="paper-b", modality="text"),
        Citation(source_name="paper-c", modality="table", section="tab-1"),
    ]


def test_retrieval_service_uses_backend_native_search_façade(monkeypatch) -> None:
    runtime = _runtime_settings()
    service = RetrievalService(runtime)

    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_text_documents",
        lambda query, runtime_settings, top_k=6, mode=None: [
            Document(page_content="native-text", metadata={"modality": "text", "chunk_id": "c1"})
        ],
    )
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", lambda *args, **kwargs: [])

    result = service.retrieve(query="What is hard carbon?", plan=_plan(TaskType.FACT_QA))

    assert [doc.page_content for doc in result.documents] == ["native-text"]


def test_retrieval_service_merges_text_figure_and_image_candidates(monkeypatch) -> None:
    runtime = _runtime_settings(image_top_k=2, image_score_weight=0.35)
    service = RetrievalService(runtime)

    text_docs = [
        Document(
            page_content="The paragraph discussing Fig. 3 references panel b.",
            metadata={
                "modality": "text",
                "chunk_id": "c-1",
                "source_name": "paper-a",
                "referenced_figures": ["fig_3"],
                "referenced_panels": ["fig_3b"],
            },
        )
    ]
    figure_docs = [
        Document(
            page_content="panel a caption",
            metadata={
                "modality": "figure_caption",
                "source_name": "paper-a",
                "figure_id": "fig_3",
                "figure_group_id": "paper::fig::3",
                "panel_id": "fig_3a",
                "panel_label": "a",
                "image_path": "/tmp/fig3.png",
            },
        )
    ]
    image_docs = [
        Document(
            page_content="panel b image hit",
            metadata={
                "modality": "image",
                "source_name": "paper-a",
                "figure_id": "fig_3",
                "figure_group_id": "paper::fig::3",
                "panel_id": "fig_3b",
                "panel_label": "b",
                "image_path": "/tmp/fig3.png",
            },
        )
    ]

    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_text_documents", lambda *args, **kwargs: text_docs)
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", lambda *args, **kwargs: figure_docs)
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: [])

    observed: dict[str, object] = {}

    def _search_images(query: str, runtime_settings: RetrievalRuntimeSettings, top_k: int, mode: str | None = None):
        observed["top_k"] = top_k
        return image_docs

    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", _search_images)

    result = service.retrieve(query="What does Fig. 3b show?", plan=_plan(TaskType.FACT_QA))

    assert observed["top_k"] == runtime.image_top_k
    assert result.retrieved_by_tool["image"] == image_docs
    assert result.documents[0].metadata["panel_id"] == "fig_3b"
    assert result.documents[0].metadata["retrieval_channel"] in {"image", "hybrid_image"}
    assert any(citation.panel_id == "fig_3b" for citation in result.citations)


def test_combine_documents_keeps_distinct_visual_evidence_with_same_caption() -> None:
    combined = retrieval_module._combine_documents(
        [
            [
                Document(
                    page_content="shared caption",
                    metadata={
                        "modality": "figure_caption",
                        "source_name": "paper-a",
                        "figure_id": "fig_3",
                        "panel_id": "fig_3a",
                        "image_path": "/tmp/fig3.png",
                    },
                ),
                Document(
                    page_content="shared caption",
                    metadata={
                        "modality": "figure_caption",
                        "source_name": "paper-a",
                        "figure_id": "fig_3",
                        "panel_id": "fig_3b",
                        "image_path": "/tmp/fig3.png",
                    },
                ),
            ]
        ],
        limit=4,
    )

    assert [doc.metadata["panel_id"] for doc in combined] == ["fig_3a", "fig_3b"]


def test_retrieval_service_keeps_group_support_document_after_multimodal_merge(monkeypatch) -> None:
    runtime = _runtime_settings(image_top_k=2, image_score_weight=0.35)
    service = RetrievalService(runtime)

    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_text_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_figure_documents",
        lambda *args, **kwargs: [
            Document(
                page_content="panel b caption",
                metadata={
                    "modality": "figure_caption",
                    "source_name": "paper-a",
                    "figure_id": "fig_3",
                    "figure_group_id": "paper::fig::3",
                    "panel_id": "fig_3b",
                    "panel_label": "b",
                    "image_path": "/tmp/fig3.png",
                },
            ),
            Document(
                page_content="shared figure caption",
                metadata={
                    "modality": "figure_group",
                    "source_name": "paper-a",
                    "figure_id": "fig_3",
                    "figure_group_id": "paper::fig::3",
                    "panel_ids": ["fig_3a", "fig_3b"],
                },
            ),
        ],
    )
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", lambda *args, **kwargs: [])

    result = service.retrieve(query="Explain Fig. 3", plan=_plan(TaskType.FACT_QA))

    modalities = [doc.metadata.get("modality") for doc in result.documents]
    assert "figure_caption" in modalities
    assert "figure_group" in modalities


def test_retrieval_service_visual_query_for_comparison_does_not_inject_equation_group(monkeypatch) -> None:
    runtime = _runtime_settings(image_top_k=2, image_score_weight=0.35)
    service = RetrievalService(runtime)

    figure_docs = [
        Document(
            page_content="panel b caption",
            metadata={
                "modality": "figure_caption",
                "source_name": "paper-a",
                "figure_id": "fig_3",
                "figure_group_id": "paper::fig::3",
                "panel_id": "fig_3b",
                "panel_label": "b",
                "image_path": "/tmp/fig3.png",
            },
        )
    ]
    equation_docs = [
        Document(
            page_content="E = mc^2",
            metadata={
                "modality": "equation",
                "source_name": "paper-a",
                "section": "eq-1",
                "chunk_id": "eq-1",
            },
        )
    ]

    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_text_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", lambda *args, **kwargs: figure_docs)
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: equation_docs)

    result = service.retrieve(query="Compare Fig. 3b with baseline", plan=_plan(TaskType.COMPARISON))

    assert result.retrieved_by_tool["equation"] == equation_docs
    assert all(document.metadata.get("modality") != "equation" for document in result.documents)


def test_retrieval_service_attaches_graph_sidecar_without_mixing_graph_documents(monkeypatch) -> None:
    runtime = _runtime_settings(graph_retrieval_enabled=True, graph_retrieval_top_k=3)
    service = RetrievalService(runtime)

    text_doc = Document(
        page_content="Layered oxides can exceed 150 mAh g-1.",
        metadata={"modality": "text", "source_name": "paper-a", "chunk_id": "t1"},
    )

    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_text_documents", lambda *args, **kwargs: [text_doc])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.merge_multimodal_results",
        lambda *args, **kwargs: [text_doc],
    )
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.retrieve_graph_context",
        lambda query, runtime_settings: GraphRAGContext(
            entities=["layered oxide"],
            community_summaries=["社区 #2: layered oxide 材料容量更高"],
            graph_context="知识图谱检索结果：layered oxide --[has_property]--> 160 mAh g-1",
        ),
    )

    result = service.retrieve(query="layered oxide capacity", plan=_plan(TaskType.FACT_QA))

    assert result.documents == [text_doc]
    assert result.graph_rag is not None
    assert result.graph_rag.entities == ["layered oxide"]
    assert all(doc.metadata.get("modality") != "graph_context" for doc in result.documents)


def test_retrieval_service_degrades_when_graph_sidecar_raises(monkeypatch) -> None:
    runtime = _runtime_settings(graph_retrieval_enabled=True, graph_retrieval_top_k=3)
    service = RetrievalService(runtime)

    text_doc = Document(
        page_content="Layered oxides can exceed 150 mAh g-1.",
        metadata={
            "modality": "text",
            "source_name": "paper-a",
            "section": "results",
            "chunk_id": "t-sidecar-1",
        },
    )

    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_text_documents", lambda *args, **kwargs: [text_doc])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.merge_multimodal_results",
        lambda *args, **kwargs: [text_doc],
    )

    def _raise_graph_sidecar(*args, **kwargs):
        raise RuntimeError("graph sidecar failure")

    monkeypatch.setattr("backend.infrastructure.research.retrieval.retrieve_graph_context", _raise_graph_sidecar)

    result = service.retrieve(query="layered oxide capacity", plan=_plan(TaskType.FACT_QA))

    assert result.documents == [text_doc]
    assert result.citations == [Citation(source_name="paper-a", section="results", modality="text")]
    assert result.extracted_records
    assert result.extracted_records[0]["max_capacity_mAh_g"] == 150.0
    assert result.graph_rag is None
