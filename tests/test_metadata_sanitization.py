from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.ingestion.extraction import enrich_documents


def test_enrich_documents_drops_empty_formula_metadata() -> None:
    documents = [
        Document(
            page_content="This paragraph discusses cycling stability without any chemical formula.",
            metadata={"source_name": "sample.md", "modality": "text"},
        )
    ]

    enriched, _ = enrich_documents(documents)

    assert "formulas" not in enriched[0].metadata
