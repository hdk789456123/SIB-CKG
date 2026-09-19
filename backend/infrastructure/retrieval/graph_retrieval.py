from __future__ import annotations

import logging
from typing import Any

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
        documents, entities, community_summaries = graph_rag_retrieve(
            query,
            extraction_path=runtime.processed_dir / "extraction_preview.jsonl",
            community_algorithm=runtime.graph_community_algorithm,
            top_k=runtime.graph_retrieval_top_k,
        )

        normalized_entities = [value.strip() for value in (entities or []) if isinstance(value, str) and value.strip()]
        normalized_community_summaries = [
            value.strip() for value in (community_summaries or []) if isinstance(value, str) and value.strip()
        ]

        payload = GraphRAGContext(
            entities=normalized_entities,
            community_summaries=normalized_community_summaries,
            graph_context=_join_graph_documents(list(documents or [])),
        )
    except Exception:
        _LOGGER.warning("GraphRAG retrieval failed", exc_info=True)
        return None

    return None if payload.is_empty() else payload
