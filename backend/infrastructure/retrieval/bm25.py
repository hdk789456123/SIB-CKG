from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.retrieval.text_index import search_chunk_candidates


def search_bm25_candidates(
    query: str,
    runtime: RetrievalRuntimeSettings,
    *,
    top_k: int,
) -> list[Document]:
    """Explicit BM25 façade over the current text candidate search index."""
    return search_chunk_candidates(query, runtime, top_k=top_k)
