from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.multimodal import clone_with_channel
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.retrieval.vectorstores import load_vector_store


def search_dense_candidates(
    query: str,
    runtime: RetrievalRuntimeSettings,
    *,
    top_k: int,
) -> list[Document]:
    if top_k <= 0:
        return []

    store = load_vector_store(runtime)
    pairs = store.similarity_search_with_relevance_scores(query, k=max(top_k, runtime.top_k))
    output: list[Document] = []
    for document, score in pairs:
        output.append(clone_with_channel(document, "dense", float(score)))
    return output
