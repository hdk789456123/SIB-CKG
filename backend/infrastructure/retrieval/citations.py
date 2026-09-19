from __future__ import annotations

from langchain_core.documents import Document


def build_citations(documents: list[Document]) -> list[dict[str, object]]:
    citations: list[dict[str, object]] = []
    seen: set[str] = set()

    for document in documents:
        metadata = document.metadata
        citation = {
            "source_name": metadata.get("source_name"),
            "display_name": metadata.get("display_name"),
            "source_title": metadata.get("source_title"),
            "original_source_name": metadata.get("original_source_name"),
            "page": metadata.get("page"),
            "section": metadata.get("section_label") or metadata.get("section"),
            "modality": metadata.get("modality"),
            "table_id": metadata.get("table_id"),
            "figure_id": metadata.get("figure_id"),
            "figure_group_id": metadata.get("figure_group_id"),
            "panel_label": metadata.get("panel_label"),
            "panel_id": metadata.get("panel_id"),
            "image_path": metadata.get("image_path"),
        }

        key = (
            f"{citation['source_name']}|{citation['display_name']}|{citation['source_title']}|"
            f"{citation['original_source_name']}|{citation['page']}|{citation['modality']}|"
            f"{citation['table_id']}|{citation['figure_id']}|{citation['figure_group_id']}|"
            f"{citation['panel_label']}|{citation['panel_id']}|{citation['image_path']}"
        )
        if key in seen:
            continue
        seen.add(key)
        citations.append(citation)

    return citations


def build_citations_tool(documents: list[Document]) -> list[dict[str, object]]:
    return build_citations(documents)
