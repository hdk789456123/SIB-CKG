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
    if getattr(runtime, "bound_hybrid_index_dir", None) is not None:
        from backend.infrastructure.retrieval.bound_index_store import runtime_index
        return runtime_index(runtime).search(query, top_k=max(top_k, runtime.top_k), channel="dense")

    store = load_vector_store(runtime)
    pairs = store.similarity_search_with_relevance_scores(query, k=max(top_k, runtime.top_k))
    output: list[Document] = []
    for document, score in pairs:
        output.append(clone_with_channel(document, "dense", float(score)))
    return output
