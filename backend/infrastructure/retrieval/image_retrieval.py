from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.image_index import search_image_records
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings


def search_image_candidates(
    query: str,
    runtime: RetrievalRuntimeSettings,
    *,
    top_k: int | None = None,
) -> list[Document]:
    """Explicit image retrieval façade over the current image index loader."""
    return search_image_records(query, runtime, top_k=top_k)
