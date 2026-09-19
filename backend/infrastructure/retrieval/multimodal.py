from __future__ import annotations

import re

from langchain_core.documents import Document

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9\-\+\.]+")
VISUAL_QUERY_HINTS = {
    "figure",
    "fig",
    "image",
    "panel",
    "photo",
    "microscopy",
    "microstructure",
    "morphology",
    "schematic",
    "diagram",
    "plot",
    "curve",
    "sem",
    "tem",
    "xrd",
    "xps",
    "raman",
}
TABLE_QUERY_HINTS = {
    "table",
    "compare",
    "comparison",
    "summary",
    "capacity",
    "retention",
    "cycle",
    "c-rate",
    "electrolyte",
    "performance",
}
_VISUAL_MODALITIES = {"figure", "figure_caption", "figure_group", "image"}


def _tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for token in TOKEN_PATTERN.findall(text):
        normalized = token.lower().strip(".,;:!?()[]{}\"'")
        if normalized:
            tokens.append(normalized)
    return tokens


def _query_hint_overlap(query: str, hints: set[str]) -> bool:
    return bool(set(_tokenize(query)).intersection(hints))


def _reciprocal_rank(rank: int) -> float:
    return 1.0 / (60 + rank)


def _collect_references(documents: list[Document]) -> tuple[frozenset[str], frozenset[str]]:
    figures: set[str] = set()
    panels: set[str] = set()
    for document in documents:
        for item in document.metadata.get("referenced_figures") or []:
            if item:
                figures.add(str(item))
        for item in document.metadata.get("referenced_panels") or []:
            if item:
                panels.add(str(item))
    return frozenset(figures), frozenset(panels)


def query_prefers_visual(query: str) -> bool:
    return _query_hint_overlap(query, VISUAL_QUERY_HINTS)


def document_key(document: Document) -> str:
    metadata = document.metadata
    image_path = metadata.get("image_path")
    if image_path:
        panel_id = metadata.get("panel_id", "")
        panel_label = metadata.get("panel_label", "")
        figure_id = metadata.get("figure_id", "")
        return f"image:{image_path}:{panel_id}:{panel_label}:{figure_id}"
    return (
        f"{metadata.get('source_name') or metadata.get('source', '')}:"
        f"{metadata.get('chunk_id', '')}:"
        f"{metadata.get('page', '')}:"
        f"{metadata.get('raw_doc_index', '')}:"
        f"{metadata.get('figure_group_id', '')}:"
        f"{metadata.get('table_id', '')}"
    )


def group_key(document: Document) -> str:
    metadata = document.metadata
    return (
        str(metadata.get("evidence_group_id") or "")
        or str(metadata.get("figure_group_id") or "")
        or str(metadata.get("table_id") or "")
    )


def modality_bonus(
    document: Document,
    query: str,
    query_referenced_figures: frozenset[str] | None = None,
    query_referenced_panels: frozenset[str] | None = None,
) -> float:
    metadata = document.metadata
    modality = str(metadata.get("modality", "text")).lower()
    bonus = 0.0

    if query_prefers_visual(query) and modality in _VISUAL_MODALITIES:
        bonus += 0.06
    if _query_hint_overlap(query, TABLE_QUERY_HINTS) and modality == "table":
        bonus += 0.06
    if modality == "image":
        bonus += 0.01

    if query_referenced_figures and modality in _VISUAL_MODALITIES:
        figure_id = str(
            metadata.get("figure_id")
            or metadata.get("parent_figure_id")
            or metadata.get("figure_group_id")
            or ""
        )
        if figure_id and figure_id in query_referenced_figures:
            bonus += 0.08

    if query_referenced_panels and modality in _VISUAL_MODALITIES:
        panel_candidates: set[str] = set()
        panel_id = metadata.get("panel_id")
        if panel_id:
            panel_candidates.add(str(panel_id))
        for candidate in metadata.get("panel_ids") or []:
            if candidate:
                panel_candidates.add(str(candidate))
        if panel_candidates.intersection(query_referenced_panels):
            bonus += 0.12

    return bonus


def clone_with_channel(document: Document, channel: str, score: float) -> Document:
    metadata = dict(document.metadata)
    metadata["retrieval_channel"] = channel
    metadata["retrieval_score"] = round(score, 4)
    return Document(page_content=document.page_content, metadata=metadata)


def _merge_channel(existing_channel: str, incoming_channel: str) -> str:
    channels = {existing_channel, incoming_channel}
    if "hybrid_image" in channels:
        return "hybrid_image"
    if "image" in channels:
        return "hybrid_image"
    if "figure" in channels:
        return "figure"
    if existing_channel == incoming_channel:
        return existing_channel
    return incoming_channel


def merge_multimodal_results(
    *,
    query: str,
    text_results: list[Document],
    figure_results: list[Document],
    image_results: list[Document],
    top_k: int,
    image_top_k: int,
    image_score_weight: float,
) -> list[Document]:
    referenced_figures, referenced_panels = _collect_references(text_results)
    merged: dict[str, tuple[float, Document]] = {}

    for channel, documents, weight in (
        ("text", text_results, 1.0),
        ("figure", figure_results, 1.0),
        ("image", image_results, image_score_weight),
    ):
        for rank, document in enumerate(documents, start=1):
            score = (weight * _reciprocal_rank(rank)) + modality_bonus(
                document,
                query,
                referenced_figures,
                referenced_panels,
            )
            source_channel = str(document.metadata.get("retrieval_channel", channel))
            key = document_key(document)
            existing = merged.get(key)
            if existing is None:
                merged[key] = (score, clone_with_channel(document, source_channel, score))
                continue

            combined_score = existing[0] + score
            existing_channel = str(existing[1].metadata.get("retrieval_channel", "text"))
            combined_channel = _merge_channel(
                existing_channel=existing_channel,
                incoming_channel=source_channel,
            )
            merged[key] = (
                combined_score,
                clone_with_channel(document, combined_channel, combined_score),
            )

    group_counts: dict[str, int] = {}
    for _, document in merged.values():
        key = group_key(document)
        if key:
            group_counts[key] = group_counts.get(key, 0) + 1

    reranked: list[tuple[float, Document]] = []
    for score, document in merged.values():
        final_score = score
        key = group_key(document)
        if key and group_counts.get(key, 0) > 1:
            final_score += 0.03 * min(group_counts[key], 3)
        reranked.append(
            (
                final_score,
                clone_with_channel(
                    document,
                    str(document.metadata.get("retrieval_channel", "text")),
                    final_score,
                ),
            )
        )

    reranked.sort(key=lambda item: item[0], reverse=True)

    selected: list[Document] = []
    selected_keys: set[str] = set()
    supported_groups: set[str] = set()
    extra_limit = top_k + image_top_k

    for score, document in reranked:
        key = document_key(document)
        if key in selected_keys:
            continue
        selected.append(
            clone_with_channel(
                document,
                str(document.metadata.get("retrieval_channel", "text")),
                score,
            )
        )
        selected_keys.add(key)
        if len(selected) >= top_k:
            break

    for _, document in reranked:
        if len(selected) >= extra_limit:
            break
        key = document_key(document)
        key_group = group_key(document)
        if not key_group or key_group in supported_groups or key in selected_keys:
            continue
        if any(group_key(existing) == key_group for existing in selected):
            selected.append(document)
            selected_keys.add(key)
            supported_groups.add(key_group)

    return selected
