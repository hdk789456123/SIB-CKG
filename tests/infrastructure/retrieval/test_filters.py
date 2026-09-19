from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.filters import apply_metadata_filter, parse_filter_conditions


def test_parse_filter_conditions_extracts_capacity_threshold() -> None:
    conditions = parse_filter_conditions("Please find materials with capacity > 200 mAh/g")

    assert conditions == [
        {
            "field": "max_capacity_mAh_g",
            "op": "gt",
            "value": 200.0,
        }
    ]


def test_apply_metadata_filter_falls_back_to_original_when_empty() -> None:
    docs = [
        Document(page_content="doc-1", metadata={"max_capacity_mAh_g": 150}),
        Document(page_content="doc-2", metadata={"max_capacity_mAh_g": 180}),
    ]

    filtered = apply_metadata_filter(
        docs,
        [{"field": "max_capacity_mAh_g", "op": "gt", "value": 200.0}],
    )

    assert filtered == docs
