from __future__ import annotations

import logging

from langchain_core.documents import Document

from backend.infrastructure.diagnostics import report_degradation

from .bm25 import search_bm25_candidates
from .dense import search_dense_candidates
from .hybrid import search_hybrid_candidates
from .hyde import expand_query_with_hyde
from .image_index import search_image_records
from .runtime import RetrievalRuntimeSettings

_TEXT_MODALITIES = {"text"}
_TABLE_MODALITIES = {"table"}
_FIGURE_MODALITIES = {"figure", "figure_caption", "figure_group", "image"}
_EQUATION_MODALITIES = {"equation"}
_LOGGER = logging.getLogger(__name__)


def _filter_by_modality(documents: list[Document], modalities: set[str], *, top_k: int) -> list[Document]:
    matched = [doc for doc in documents if str(doc.metadata.get("modality", "text")).lower() in modalities]
    return matched[:top_k]


def _resolve_mode(runtime: RetrievalRuntimeSettings, mode: str | None) -> str:
    resolved = (mode or runtime.retrieval_mode or "hybrid").strip().lower()
    return resolved if resolved in {"dense", "bm25", "hybrid"} else "hybrid"


def _candidate_pool(
    *,
    query: str,
    runtime: RetrievalRuntimeSettings,
    top_k: int,
    mode: str | None,
) -> list[Document]:
    effective_top_k = max(top_k * 2, runtime.top_k)
    resolved_mode = _resolve_mode(runtime, mode)

    if resolved_mode == "dense":
        dense_query = expand_query_with_hyde(query, runtime)
        return search_dense_candidates(dense_query, runtime, top_k=effective_top_k)
    if resolved_mode == "bm25":
        return search_bm25_candidates(query, runtime, top_k=effective_top_k)

    dense_query = expand_query_with_hyde(query, runtime)
    return search_hybrid_candidates(
        query=query,
        dense_query=dense_query,
        runtime=runtime,
        top_k=effective_top_k,
    )


def search_text_documents(
    query: str,
    runtime: RetrievalRuntimeSettings,
    top_k: int = 6,
    mode: str | None = None,
) -> list[Document]:
    docs = _candidate_pool(query=query, runtime=runtime, top_k=top_k, mode=mode)
    return _filter_by_modality(docs, _TEXT_MODALITIES, top_k=top_k)


def search_table_documents(
    query: str,
    runtime: RetrievalRuntimeSettings,
    top_k: int = 5,
    mode: str | None = None,
) -> list[Document]:
    docs = _candidate_pool(query=query, runtime=runtime, top_k=top_k, mode=mode)
    return _filter_by_modality(docs, _TABLE_MODALITIES, top_k=top_k)


def search_figure_documents(
    query: str,
    runtime: RetrievalRuntimeSettings,
    top_k: int = 4,
    mode: str | None = None,
) -> list[Document]:
    if top_k <= 0:
        return []
    try:
        docs = _candidate_pool(query=query, runtime=runtime, top_k=top_k, mode=mode)
    except Exception as error:
        report_degradation("figure_retrieval", "native_search_failed", error)
        if runtime.figure_index_dir is None:
            raise
        _LOGGER.warning("Native figure candidate retrieval failed; using the configured standalone figure index", exc_info=True)
        docs = []
    native = _filter_by_modality(docs, _FIGURE_MODALITIES, top_k=top_k)
    if runtime.figure_index_dir is None:
        return native
    from .figure_index import search_indexed_figure_documents
    from .multimodal import document_key

    try:
        indexed = search_indexed_figure_documents(
            query, runtime.figure_index_dir, mode=_resolve_mode(runtime, mode), top_k=top_k,
        )
    except Exception as error:
        report_degradation("figure_retrieval", "configured_index_failed", error)
        indexed = []
    if not indexed:
        return native
    # Fuse only the visual candidate lists, keeping both channels' provenance.
    merged: dict[str, tuple[float, Document]] = {}
    for ranking in (native, indexed):
        for rank, doc in enumerate(ranking, 1):
            key = document_key(doc)
            score = merged.get(key, (0.0, doc))[0] + 1 / (60 + rank)
            # Prefer the source-verified description when both point to one image.
            merged[key] = (score, doc)
    return [d for _, d in sorted(merged.values(), key=lambda x: -x[0])[:top_k]]


def search_equation_documents(
    query: str,
    runtime: RetrievalRuntimeSettings,
    top_k: int = 3,
    mode: str | None = None,
) -> list[Document]:
    docs = _candidate_pool(query=query, runtime=runtime, top_k=top_k, mode=mode)
    return _filter_by_modality(docs, _EQUATION_MODALITIES, top_k=top_k)


def search_image_documents(
    query: str,
    runtime: RetrievalRuntimeSettings,
    top_k: int | None = None,
    mode: str | None = None,
) -> list[Document]:
    del mode
    effective_top_k = top_k if top_k is not None else runtime.image_top_k
    return search_image_records(query, runtime, top_k=top_k)[:effective_top_k]
