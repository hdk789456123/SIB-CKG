from __future__ import annotations

import logging
from functools import partial
from typing import Any

from langchain_core.documents import Document

from backend.infrastructure.diagnostics import report_degradation
from backend.infrastructure.graph.retrieval import graph_rag_retrieve
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.workflows.research.contracts import GraphRAGContext

_LOGGER = logging.getLogger(__name__)


def _join_graph_documents(documents: list[Any]) -> str:
    sections: list[str] = []
    for document in documents:
        page_content = getattr(document, "page_content", "")
        if not isinstance(page_content, str):
            continue
        content = page_content.strip()
        if content:
            sections.append(content)
    return "\n\n".join(sections)


def retrieve_graph_context(query: str, runtime: RetrievalRuntimeSettings) -> GraphRAGContext | None:
    if not runtime.graph_retrieval_enabled:
        return None

    try:
        graph_v2_dir = runtime.graph_v2_dir
        if (
            graph_v2_dir is not None
            and (graph_v2_dir / "nodes.jsonl").is_file()
            and (graph_v2_dir / "edges.jsonl").is_file()
        ):
            from backend.infrastructure.graph.v2_retrieval import graph_v2_retrieve
            from backend.infrastructure.retrieval.graph_entity_linking import (
                build_local_graph_embedder,
                local_graph_model_identity,
            )

            entity_resolution_enabled = getattr(runtime, "graph_entity_resolution_enabled", True)
            vector_factory = None
            vector_identity = None
            if (
                entity_resolution_enabled
                and runtime.graph_entity_linking_enabled
                and runtime.graph_entity_model_path is not None
            ):
                vector_identity = local_graph_model_identity(runtime.graph_entity_model_path)
                if vector_identity is not None:
                    vector_factory = partial(
                        build_local_graph_embedder, runtime.graph_entity_model_path
                    )
                else:
                    report_degradation("graph_entity_linker", "configured_model_unavailable")
            elif entity_resolution_enabled and runtime.graph_entity_linking_enabled:
                report_degradation("graph_entity_linker", "model_not_configured")

            documents, entities, community_summaries = graph_v2_retrieve(
                query,
                graph_dir=graph_v2_dir,
                aliases_path=runtime.project_root / "data/kg/aliases.csv",
                top_k=runtime.graph_retrieval_top_k,
                entity_resolution_enabled=entity_resolution_enabled,
                figure_evidence_path=runtime.figure_evidence_path,
                vector_embedder_factory=vector_factory,
                vector_cache_key=(vector_identity, "local-cpu") if vector_factory else None,
            )
        else:
            if not getattr(runtime, "graph_entity_resolution_enabled", True):
                raise ValueError(
                    "full entity-linking ablation requires an explicit v2 source graph"
                )
            if graph_v2_dir is not None:
                report_degradation("graph_retrieval", "configured_v2_snapshot_missing")
            documents, entities, community_summaries = graph_rag_retrieve(
                query,
                extraction_path=runtime.processed_dir / "extraction_preview.jsonl",
                community_algorithm=runtime.graph_community_algorithm,
                top_k=runtime.graph_retrieval_top_k,
            )

        normalized_entities = [
            value.strip() for value in (entities or []) if isinstance(value, str) and value.strip()
        ]
        normalized_community_summaries = [
            value.strip()
            for value in (community_summaries or [])
            if isinstance(value, str) and value.strip()
        ]

        evidence_documents = [
            document for document in (documents or []) if isinstance(document, Document)
        ]
        payload = GraphRAGContext(
            entities=normalized_entities,
            community_summaries=normalized_community_summaries,
            graph_context=_join_graph_documents(evidence_documents),
            evidence_documents=evidence_documents,
        )
    except Exception as error:
        report_degradation("graph_retrieval", "retrieval_failed", error)
        _LOGGER.warning("GraphRAG retrieval failed", exc_info=True)
        return None

    return None if payload.is_empty() else payload
