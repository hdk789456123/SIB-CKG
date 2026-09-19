from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.figures import (
    format_visual_evidence_block,
    is_visual_document,
    summarize_figure_documents,
)


def test_is_visual_document_true_for_supported_modality() -> None:
    document = Document(page_content="caption", metadata={"modality": "figure_caption"})

    assert is_visual_document(document) is True


def test_is_visual_document_false_for_non_visual_or_missing_modality() -> None:
    non_visual = Document(page_content="text", metadata={"modality": "text"})
    missing_modality = Document(page_content="text", metadata={})

    assert is_visual_document(non_visual) is False
    assert is_visual_document(missing_modality) is False


def test_summarize_figure_documents_preserves_panel_group_and_channel_metadata() -> None:
    visual_document = Document(
        page_content="Panel B displays layered morphology with clear edge contrast.",
        metadata={
            "modality": "figure_caption",
            "figure_group_id": "paper::fig::3",
            "figure_id": "fig_3",
            "panel_id": "fig_3b",
            "panel_label": "b",
            "source_name": "paper.pdf",
            "section": "Results",
            "image_path": "/tmp/fig3.png",
            "retrieval_channel": "hybrid_image",
            "figure_group_caption": "Figure 3. Structural characterization across panels.",
        },
    )
    non_visual_document = Document(
        page_content="This is body text and should not be included.",
        metadata={"modality": "text", "source_name": "paper.pdf", "section": "Results"},
    )

    summaries = summarize_figure_documents([visual_document, non_visual_document])

    assert summaries == [
        {
            "figure_group_id": "paper::fig::3",
            "figure_id": "fig_3",
            "panel_id": "fig_3b",
            "panel_label": "b",
            "source_name": "paper.pdf",
            "section": "Results",
            "caption": "Figure 3. Structural characterization across panels.",
            "image_path": "/tmp/fig3.png",
            "retrieval_channel": "hybrid_image",
        }
    ]


def test_format_visual_evidence_block_includes_figure_panel_channel_and_shared_caption() -> None:
    document = Document(
        page_content="Panel B reveals layered morphology under SEM imaging.",
        metadata={
            "modality": "image",
            "source_name": "paper v1.pdf",
            "page": 7,
            "section": "Main Results",
            "retrieval_channel": "hybrid_image",
            "figure_id": "fig_3",
            "figure_group_id": "paper::fig::3",
            "panel_id": "fig_3b",
            "panel_label": "b",
            "image_path": "/tmp/fig3.png",
            "figure_group_caption": "Figure 3. Structural characterization across panels.",
            "image_label": "Panel b: SEM image of layered particles.",
        },
    )

    block = format_visual_evidence_block(document, index=2)

    assert "[2]" in block
    assert 'source_name="paper v1.pdf"' in block
    assert 'section="Main Results"' in block
    assert "figure_id=fig_3" in block
    assert "figure_group_id=paper::fig::3" in block
    assert "panel_id=fig_3b" in block
    assert "panel_label=b" in block
    assert 'image_path="/tmp/fig3.png"' in block
    assert "retrieval_channel=hybrid_image" in block
    assert "Panel B reveals layered morphology under SEM imaging." in block
    assert "Shared caption: Figure 3. Structural characterization across panels." in block
    assert "Panel note: Panel b: SEM image of layered particles." in block


def test_format_visual_evidence_block_uses_defaults_when_metadata_missing() -> None:
    document = Document(page_content="A visual excerpt.", metadata={"modality": "image"})

    block = format_visual_evidence_block(document)

    assert 'source_name="unknown"' in block
    assert "page=n/a" in block
    assert 'section="root"' in block
    assert "retrieval_channel=unknown" in block
