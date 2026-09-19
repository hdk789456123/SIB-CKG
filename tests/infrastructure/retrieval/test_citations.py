from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.citations import build_citations, build_citations_tool


def test_build_citations_dedupes_and_preserves_field_mapping() -> None:
    docs = [
        Document(
            page_content="doc-1",
            metadata={
                "source_name": "paper-a",
                "display_name": "Friendly Paper Title",
                "source_title": "Friendly Paper Title",
                "original_source_name": "paper-a.pdf",
                "original_source": "/tmp/paper-a.pdf",
                "source_sha256": "abc123",
                "page": 3,
                "section_label": "results",
                "modality": "figure",
                "figure_id": "fig-1",
                "panel_id": "fig-1a",
                "panel_label": "a",
                "image_path": "fig1a.png",
            },
        ),
        Document(
            page_content="doc-dup",
            metadata={
                "source_name": "paper-a",
                "display_name": "Friendly Paper Title",
                "source_title": "Friendly Paper Title",
                "original_source_name": "paper-a.pdf",
                "original_source": "/tmp/paper-a.pdf",
                "source_sha256": "abc123",
                "page": 3,
                "section_label": "results",
                "modality": "figure",
                "figure_id": "fig-1",
                "panel_id": "fig-1a",
                "panel_label": "a",
                "image_path": "fig1a.png",
            },
        ),
        Document(
            page_content="doc-2",
            metadata={
                "source_name": "paper-a",
                "page": 3,
                "section": "fallback-section",
                "modality": "table",
                "table_id": "tbl-1",
            },
        ),
    ]

    citations = build_citations(docs)

    assert len(citations) == 2
    assert citations[0] == {
        "source_name": "paper-a",
        "display_name": "Friendly Paper Title",
        "source_title": "Friendly Paper Title",
        "original_source_name": "paper-a.pdf",
        "page": 3,
        "section": "results",
        "modality": "figure",
        "table_id": None,
        "figure_id": "fig-1",
        "figure_group_id": None,
        "panel_label": "a",
        "panel_id": "fig-1a",
        "image_path": "fig1a.png",
    }
    assert citations[1]["section"] == "fallback-section"
    assert "original_source" not in citations[0]
    assert "source_sha256" not in citations[0]


def test_build_citations_tool_matches_helper() -> None:
    docs = [Document(page_content="doc", metadata={"source_name": "paper-a"})]

    assert build_citations_tool(docs) == build_citations(docs)
