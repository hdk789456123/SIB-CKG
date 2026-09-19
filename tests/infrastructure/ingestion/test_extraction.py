from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.ingestion.extraction import enrich_documents
from backend.infrastructure.retrieval.metadata_extraction import (
    extract_metadata as retrieval_extract_metadata,
)


def test_enrich_documents_emits_cathode_specific_fields_for_text_rows() -> None:
    _, rows = enrich_documents(
        [
            Document(
                page_content=(
                    "Mg-doped P2 layered oxide Na0.67Mn0.9Mg0.1O2 was prepared by solid-state reaction "
                    "and characterized by XRD and SEM in a 2.0-4.2 V window."
                ),
                metadata={"modality": "text", "source_name": "sample.md", "page": 2, "section": "results"},
            )
        ]
    )

    row = rows[0]
    assert row["evidence_type"] == "text"
    assert row["page"] == 2
    assert row["dopant"] == "Mg"
    assert row["structure_type"] == "P2"
    assert row["synthesis_method"] == "solid-state reaction"
    assert row["characterization_method"] == "XRD; SEM"
    assert row["voltage_window"] == "2.0-4.2 V"


def test_enrich_documents_uses_table_columns_and_text_fallback_for_cathode_fields() -> None:
    page_content = (
        "Table 2. The narrative says this is a Mg-doped O3 prussian blue analog prepared by hydrothermal "
        "treatment and characterized by XRD."
    )
    _, rows = enrich_documents(
        [
                Document(
                    page_content=page_content,
                metadata={
                    "modality": "table",
                    "source_name": "sample.md",
                    "page": 7,
                    "table_id": "table_2",
                    "table_kind": "matrix",
                    "table_headers": ["Material", "Structure", "Cathode type", "Capacity (mAh g-1)"],
                    "table_rows": [["Na0.67Mn0.9Mg0.1O2", "P2", "layered oxide", "156"]],
                    "table_schema": [
                        {"index": 0, "header": "Material", "field": "material_name"},
                        {"index": 1, "header": "Structure", "field": "structure_type"},
                        {"index": 2, "header": "Cathode type", "field": "cathode_family"},
                        {"index": 3, "header": "Capacity (mAh g-1)", "field": "capacity_mAh_g"},
                    ],
                },
            )
        ]
    )

    row = rows[0]
    retrieval_metadata = retrieval_extract_metadata(page_content)
    assert row["evidence_type"] == "table"
    assert row["page"] == 7
    assert row["material_name"] == "Na0.67Mn0.9Mg0.1O2"
    assert row["capacity_mAh_g"] == 156.0
    assert row["material_name"] != "layered oxide"
    assert row["material_name"] != "O3"
    assert row["dopant"] == "Mg"
    assert row["structure_type"] == "P2"
    assert row["synthesis_method"] == "hydrothermal"
    assert row["characterization_method"] == "XRD"
    assert row.get("voltage_window") is None
    assert retrieval_metadata["structure_type"] == "O3"
    assert retrieval_metadata["cathode_family"] == "prussian blue analog"
    assert retrieval_metadata["synthesis_method"] == "hydrothermal"
    assert retrieval_metadata["characterization_method"] == "XRD"


def test_enrich_documents_prefers_table_columns_and_separates_structure_from_cathode_family() -> None:
    _, rows = enrich_documents(
        [
            Document(
                page_content=(
                    "Conflict text says O3 layered oxide with cathode family P2 in a 2.0-4.2 V window, "
                    "but the table columns should decide."
                ),
                metadata={
                    "modality": "table",
                    "source_name": "sample.md",
                    "page": 9,
                    "table_id": "table_3",
                    "table_kind": "matrix",
                    "table_headers": ["Structure", "Cathode type", "Capacity (mAh g-1)"],
                    "table_rows": [["P2", "layered oxide", "156"]],
                    "table_schema": [
                        {"index": 0, "header": "Structure", "field": "structure_type"},
                        {"index": 1, "header": "Cathode type", "field": "cathode_family"},
                        {"index": 2, "header": "Capacity (mAh g-1)", "field": "capacity_mAh_g"},
                    ],
                },
            )
        ]
    )

    row = rows[0]
    assert row["evidence_type"] == "table"
    assert row["page"] == 9
    assert row["structure_type"] == "P2"
    assert row["cathode_family"] == "layered oxide"
    assert row["voltage_window"] == "2.0-4.2 V"
    assert row["material_name"] != "layered oxide"


def test_enrich_documents_does_not_treat_cathode_type_as_material_name() -> None:
    _, rows = enrich_documents(
        [
            Document(
                page_content="The surrounding text mentions O3 and prussian blue analog, but only the columns matter.",
                metadata={
                    "modality": "table",
                    "source_name": "sample.md",
                    "page": 10,
                    "table_id": "table_4",
                    "table_kind": "matrix",
                    "table_headers": ["Cathode type", "Structure"],
                    "table_rows": [["layered oxide", "P2"]],
                    "table_schema": [
                        {"index": 0, "header": "Cathode type", "field": "cathode_family"},
                        {"index": 1, "header": "Structure", "field": "structure_type"},
                    ],
                },
            )
        ]
    )

    row = rows[0]
    assert row["page"] == 10
    assert row["material_name"] is None
    assert row["cathode_family"] == "layered oxide"
    assert row["structure_type"] == "P2"


def test_enrich_documents_falls_back_to_document_context_when_columns_are_missing() -> None:
    _, rows = enrich_documents(
        [
            Document(
                page_content=(
                    "The narrative says this is an O3 prussian blue analog prepared by hydrothermal treatment "
                    "and characterized by XRD."
                ),
                metadata={
                    "modality": "table",
                    "source_name": "sample.md",
                    "page": 11,
                    "table_id": "table_5",
                    "table_kind": "matrix",
                    "table_headers": ["Material", "Capacity (mAh g-1)"],
                    "table_rows": [["Na0.67Mn0.9Mg0.1O2", "156"]],
                    "table_schema": [
                        {"index": 0, "header": "Material", "field": "material_name"},
                        {"index": 1, "header": "Capacity (mAh g-1)", "field": "capacity_mAh_g"},
                    ],
                },
            )
        ]
    )

    row = rows[0]
    assert row["page"] == 11
    assert row["structure_type"] == "O3"
    assert row["cathode_family"] == "prussian blue analog"
    assert row["synthesis_method"] == "hydrothermal"
    assert row["characterization_method"] == "XRD"


def test_enrich_documents_matches_retrieval_metadata_for_ambiguous_c_rate_text() -> None:
    content = "NaFePO4 delivered 110 mAh g-1 at 15 C after 100 cycles."

    _, rows = enrich_documents(
        [
            Document(
                page_content=content,
                metadata={"modality": "text", "source_name": "sample.md", "page": 4, "section": "results"},
            )
        ]
    )

    retrieval_metadata = retrieval_extract_metadata(content)
    row = rows[0]
    assert row["evidence_type"] == "text"
    assert row["page"] == 4
    assert row["max_c_rate"] == retrieval_metadata["max_c_rate"] == 15.0
    assert row["temperature_c"] == retrieval_metadata["temperature_c"] is None
