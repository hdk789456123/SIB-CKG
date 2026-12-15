from __future__ import annotations

import logging
from collections.abc import Iterable

from langchain_core.documents import Document

from backend.domain.chat import TaskType
from backend.domain.citation import Citation
from backend.infrastructure.diagnostics import report_degradation
from backend.infrastructure.retrieval.citations import append_graph_citations, build_citations
from backend.infrastructure.retrieval.extract import extract_metrics_tool
from backend.infrastructure.retrieval.filters import apply_metadata_filter, parse_filter_conditions
from backend.infrastructure.retrieval.graph_retrieval import retrieve_graph_context
from backend.infrastructure.retrieval.multimodal import merge_multimodal_results
from backend.infrastructure.retrieval.rerank import rerank_documents
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.retrieval.search import (
    search_equation_documents,
    search_figure_documents,
    search_image_documents,
    search_table_documents,
    search_text_documents,
)
from backend.workflows.research.contracts import ResearchPlanDraft, RetrievedContext

logger = logging.getLogger(__name__)

_COMBINE_LIMITS: dict[TaskType, tuple[list[str], int]] = {
    TaskType.FACT_QA: (["table", "multimodal", "equation"], 16),
    TaskType.COMPARISON: (["table", "multimodal"], 20),
    TaskType.SUMMARY: (["table", "multimodal", "equation"], 20),
    TaskType.REPORT: (["multimodal", "table", "equation"], 24),
}

_FINAL_LIMITS: dict[TaskType, int] = {
    TaskType.FACT_QA: 8,
    TaskType.COMPARISON: 10,
    TaskType.SUMMARY: 10,
    TaskType.REPORT: 12,
}

_PLAN_FOCUS_TO_GROUP = {
    "figure": "multimodal",
    "image": "multimodal",
    "text": "multimodal",
    "multimodal": "multimodal",
    "table": "table",
    "equation": "equation",
}

_MULTIMODAL_TEXT_MODALITIES = {"text"}
_MULTIMODAL_VISUAL_MODALITIES = {"figure", "figure_caption", "figure_group", "image"}


def _identity_fragment(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        return "|".join(str(item) for item in value)
    return str(value)


def _document_key(document: Document) -> tuple[str, ...]:
    metadata = document.metadata
    return (
        _identity_fragment(metadata.get("chunk_id")),
        _identity_fragment(metadata.get("doc_id")),
        _identity_fragment(metadata.get("source_name") or metadata.get("source")),
        _identity_fragment(metadata.get("modality") or "text"),
        _identity_fragment(metadata.get("table_id")),
        _identity_fragment(metadata.get("figure_group_id")),
        _identity_fragment(metadata.get("figure_id")),
        _identity_fragment(metadata.get("panel_id")),
        _identity_fragment(metadata.get("panel_ids")),
        _identity_fragment(metadata.get("section")),
        _identity_fragment(metadata.get("page")),
        _identity_fragment(metadata.get("image_path")),
        document.page_content,
    )


def _combine_documents(groups: list[list[Document]], *, limit: int) -> list[Document]:
    combined: list[Document] = []
    seen: set[tuple[str, ...]] = set()
    max_group_len = max((len(group) for group in groups), default=0)

    for index in range(max_group_len):
        for group in groups:
            if index >= len(group):
                continue
            document = group[index]
            key = _document_key(document)
            if key in seen:
                continue
            seen.add(key)
            combined.append(document)
            if len(combined) >= limit:
                return combined
    return combined


def _ordered_group_names_from_plan(plan: ResearchPlanDraft, default_order: list[str]) -> list[str]:
    ordered_group_names: list[str] = []
    seen: set[str] = set()

    for focus in getattr(plan, "retrieval_focus", []) or []:
        group_name = _PLAN_FOCUS_TO_GROUP.get(str(focus).lower())
        if group_name is None or group_name in seen:
            continue
        seen.add(group_name)
        ordered_group_names.append(group_name)

    for group_name in default_order:
        if group_name in seen:
            continue
        seen.add(group_name)
        ordered_group_names.append(group_name)

    return ordered_group_names


def _multimodal_bucket(document: Document) -> str | None:
    metadata = document.metadata
    modality = str(metadata.get("modality", "")).lower()
    retrieval_channel = str(metadata.get("retrieval_channel", "")).lower()

    if modality in _MULTIMODAL_TEXT_MODALITIES or retrieval_channel == "text":
        return "text"
    if modality in _MULTIMODAL_VISUAL_MODALITIES or retrieval_channel in {"figure", "image", "hybrid_image"}:
        return "visual"
    return None


def _ordered_multimodal_documents_from_plan(
    plan: ResearchPlanDraft,
    multimodal_documents: list[Document],
) -> list[Document]:
    focus_buckets: list[str] = []
    seen_focus: set[str] = set()
    for focus in getattr(plan, "retrieval_focus", []) or []:
        focus_name = str(focus).lower()
        bucket = "text" if focus_name == "text" else "visual" if focus_name in {"figure", "image"} else None
        if bucket is None or bucket in seen_focus:
            continue
        seen_focus.add(bucket)
        focus_buckets.append(bucket)

    if len(focus_buckets) < 2:
        return multimodal_documents

    bucket_rank = {bucket: index for index, bucket in enumerate(focus_buckets)}
    indexed_documents = list(enumerate(multimodal_documents))

    def _sort_key(item: tuple[int, Document]) -> tuple[int, int]:
        index, document = item
        bucket = _multimodal_bucket(document)
        if bucket is None:
            return (len(bucket_rank) + 1, index)
        return (bucket_rank.get(bucket, len(bucket_rank)), index)

    ordered = sorted(indexed_documents, key=_sort_key)
    return [document for _, document in ordered]


class RetrievalService:
    def __init__(self, runtime_settings: RetrievalRuntimeSettings) -> None:
        self._runtime_settings = runtime_settings

    def _search(self, *, query: str, mode: str | None = None) -> dict[str, list[Document]]:
        runtime = self._runtime_settings
        return {
            "text": search_text_documents(query, runtime, top_k=6, mode=mode),
            "table": search_table_documents(query, runtime, top_k=5, mode=mode),
            "figure": search_figure_documents(query, runtime, top_k=4, mode=mode),
            "image": search_image_documents(query, runtime, top_k=runtime.image_top_k, mode=mode),
            "equation": search_equation_documents(query, runtime, top_k=3, mode=mode),
        }

    def _combine_for_plan(
        self,
        *,
        query: str,
        plan: ResearchPlanDraft,
        retrieved_by_tool: dict[str, list[Document]],
    ) -> list[Document]:
        task_type = plan.task_type
        groups_order, combine_limit = _COMBINE_LIMITS.get(task_type, _COMBINE_LIMITS[TaskType.REPORT])
        multimodal_documents = merge_multimodal_results(
            query=query,
            text_results=retrieved_by_tool["text"],
            figure_results=retrieved_by_tool["figure"],
            image_results=retrieved_by_tool["image"],
            top_k=_FINAL_LIMITS.get(task_type, _FINAL_LIMITS[TaskType.REPORT]),
            image_top_k=self._runtime_settings.image_top_k,
            image_score_weight=self._runtime_settings.image_score_weight,
        )
        multimodal_documents = _ordered_multimodal_documents_from_plan(plan, multimodal_documents)
        groups_by_name = {
            "multimodal": multimodal_documents,
            "table": retrieved_by_tool["table"],
            "equation": retrieved_by_tool["equation"],
        }
        ordered_group_names = _ordered_group_names_from_plan(plan, list(groups_order))
        groups = [groups_by_name[name] for name in ordered_group_names]
        return _combine_documents(groups, limit=combine_limit)

    def _finalize_documents(self, *, query: str, task_type: TaskType, documents: list[Document]) -> list[Document]:
        filter_conditions = parse_filter_conditions(query)
        if filter_conditions:
            documents = apply_metadata_filter(documents, filter_conditions)

        final_limit = _FINAL_LIMITS.get(task_type, _FINAL_LIMITS[TaskType.REPORT])
        runtime = self._runtime_settings
        if runtime.reranker_enabled and documents:
            try:
                return rerank_documents(
                    query,
                    documents,
                    runtime.reranker_model,
                    top_k=final_limit,
                    provider=runtime.reranker_provider,
                    device=runtime.reranker_device,
                )
            except Exception as error:
                report_degradation("reranker", "service_rerank_failed", error)
                logger.warning("Reranker failed in RetrievalService; falling back to truncation.", exc_info=True)
        return documents[:final_limit]

    @staticmethod
    def _normalize_citations(items: Iterable[Citation | dict[str, object]]) -> list[Citation]:
        citations: list[Citation] = []
        for item in items:
            citations.append(item if isinstance(item, Citation) else Citation.model_validate(item))
        return citations

    def retrieve(
        self,
        *,
        query: str,
        plan: ResearchPlanDraft,
        mode: str | None = None,
    ) -> RetrievedContext:
        effective_mode = (mode or self._runtime_settings.retrieval_mode or "hybrid").lower()
        logger.debug("RetrievalService.retrieve requested mode=%s", effective_mode)
        retrieved_by_tool = self._search(query=query, mode=mode)
        documents = self._combine_for_plan(query=query, plan=plan, retrieved_by_tool=retrieved_by_tool)
        documents = self._finalize_documents(query=query, task_type=plan.task_type, documents=documents)
        graph_rag = None
        try:
            graph_rag = retrieve_graph_context(query, self._runtime_settings)
        except Exception as error:
            report_degradation("graph_retrieval", "service_graph_failed", error)
            logger.warning(
                "GraphRAG sidecar failed in RetrievalService; continuing without graph context.",
                exc_info=True,
            )

        return RetrievedContext(
            documents=documents,
            retrieved_by_tool=retrieved_by_tool,
            extracted_records=extract_metrics_tool(documents),
            citations=self._normalize_citations(append_graph_citations(
                build_citations(documents), graph_rag.evidence_documents if graph_rag is not None else [],
            )),
            graph_rag=graph_rag,
        )
