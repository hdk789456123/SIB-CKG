from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.bm25 import search_bm25_candidates
from backend.infrastructure.retrieval.dense import search_dense_candidates
from backend.infrastructure.retrieval.multimodal import clone_with_channel, document_key
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.retrieval.sparse import search_sparse_candidates, sparse_enabled

# Weight of the optional bge-m3 learned-sparse ranking relative to the BM25 share.
M3_SPARSE_WEIGHT = 0.5


def _rrf(rank: int) -> float:
    return 1.0 / (60 + rank)


def search_hybrid_candidates(
    *,
    query: str,
    dense_query: str,
    runtime: RetrievalRuntimeSettings,
    top_k: int,
) -> list[Document]:
    """Fuse dense + sparse rankings with RRF, using sparse-only fallback when dense misses."""
    dense_docs = search_dense_candidates(dense_query, runtime, top_k=top_k * 2)
    sparse_docs = search_bm25_candidates(query, runtime, top_k=top_k * 2)

    merged: dict[str, tuple[float, Document]] = {}
    for rank, document in enumerate(dense_docs, start=1):
        key = document_key(document)
        score = runtime.hybrid_alpha * _rrf(rank)
        merged[key] = (score, clone_with_channel(document, "dense", score))

    sparse_weight = 1.0 - runtime.hybrid_alpha
    for rank, document in enumerate(sparse_docs, start=1):
        key = document_key(document)
        addition = sparse_weight * _rrf(rank)
        if key in merged:
            score, existing = merged[key]
            merged[key] = (score + addition, clone_with_channel(existing, "hybrid", score + addition))
        else:
            merged[key] = (addition, clone_with_channel(document, "bm25", addition))

    if sparse_enabled(runtime):
        m3_docs = search_sparse_candidates(query, runtime, top_k=top_k * 2)
        for rank, document in enumerate(m3_docs, start=1):
            key = document_key(document)
            addition = (1.0 - runtime.hybrid_alpha) * M3_SPARSE_WEIGHT * _rrf(rank)
            if key in merged:
                score, existing = merged[key]
                merged[key] = (score + addition, clone_with_channel(existing, "hybrid", score + addition))
            else:
                merged[key] = (addition, clone_with_channel(document, "m3sparse", addition))

    ranked = sorted(merged.values(), key=lambda item: item[0], reverse=True)
    return [
        clone_with_channel(document, str(document.metadata.get("retrieval_channel", "hybrid")), score)
        for score, document in ranked[:top_k]
    ]
