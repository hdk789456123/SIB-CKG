from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.extract import extract_metrics_tool, extract_records


def test_extract_records_preserves_shape_and_includes_only_extracted_rows(monkeypatch) -> None:
    docs = [
        Document(
            page_content="doc-1 content",
            metadata={"source_name": "paper-a", "section_label": "results", "modality": "text"},
        ),
        Document(
            page_content="doc-2 content",
            metadata={"source_name": "paper-b", "section": "discussion", "modality": "text"},
        ),
    ]

    extracted_by_content = {
        "doc-1 content": {"max_capacity_mAh_g": 120.0, "formulas": ["NaFePO4"], "unused": None},
        "doc-2 content": {"material_system": "sodium-ion"},
    }

    monkeypatch.setattr(
        "backend.infrastructure.retrieval.extract.extract_metadata",
        lambda text: extracted_by_content[text],
    )

    rows = extract_records(docs)

    assert rows == [
        {
            "modality": "text",
            "source": "paper-a",
            "section": "results",
            "evidence": "doc-1 content",
            "max_capacity_mAh_g": 120.0,
            "formulas": ["NaFePO4"],
        }
    ]


def test_extract_metrics_tool_matches_helper(monkeypatch) -> None:
    docs = [Document(page_content="doc", metadata={"source_name": "paper-a"})]

    monkeypatch.setattr(
        "backend.infrastructure.retrieval.extract.extract_metadata",
        lambda text: {"max_cycle_count": 100},
    )

    assert extract_metrics_tool(docs) == extract_records(docs)


def test_extract_records_skips_rows_with_only_empty_formula_list(monkeypatch) -> None:
    docs = [
        Document(
            page_content="This sentence contains no extraction-worthy battery metrics.",
            metadata={"source_name": "paper-a", "section_label": "discussion", "modality": "text"},
        )
    ]

    monkeypatch.setattr(
        "backend.infrastructure.retrieval.extract.extract_metadata",
        lambda text: {
            "material_system": None,
            "cathode_family": None,
            "formulas": [],
            "max_capacity_mAh_g": None,
            "best_retention_pct": None,
            "max_c_rate": None,
            "max_cycle_count": None,
            "temperature_c": None,
        },
    )

    assert extract_records(docs) == []
