from __future__ import annotations

from typing import Any

from langchain_core.documents import Document

from backend.infrastructure.retrieval.metadata_extraction import extract_metadata


def extract_records(documents: list[Document]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for document in documents:
        metadata = dict(document.metadata)
        if metadata.get("numeric_use_allowed") is False or metadata.get("measurement_eligible") is False:
            continue
        extracted = extract_metadata(document.page_content)
        row = {
            "modality": metadata.get("modality", "text"),
            "source": metadata.get("source_name"),
            "section": metadata.get("section_label") or metadata.get("section"),
            "evidence": document.page_content[:500],
        }
        row.update({key: value for key, value in extracted.items() if value is not None})
        if any(
            (
                row.get("max_capacity_mAh_g") is not None,
                row.get("best_retention_pct") is not None,
                row.get("max_cycle_count") is not None,
                bool(row.get("formulas")),
            )
        ):
            rows.append(row)
    return rows


def extract_metrics_tool(documents: list[Document]) -> list[dict[str, Any]]:
    return extract_records(documents)
