from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.multimodal import (
    document_key,
    merge_multimodal_results,
    query_prefers_visual,
)


def test_query_prefers_visual_detects_fig_with_trailing_dot() -> None:
    assert query_prefers_visual("What does Fig. 3b show?") is True


def test_merge_multimodal_results_prioritizes_matching_panel_and_preserves_channel() -> None:
    shared_path = "/tmp/fig3.png"
    text_chunk = Document(
        page_content="The answer is discussed in Fig. 3b.",
        metadata={
            "modality": "text",
            "source": "paper.md",
            "chunk_id": "c1",
            "referenced_figures": ["fig_3"],
            "referenced_panels": ["fig_3b"],
        },
    )
    panel_a = Document(
        page_content="panel a caption",
        metadata={
            "modality": "figure_caption",
            "image_path": shared_path,
            "figure_id": "fig_3",
            "figure_group_id": "paper::fig::3",
            "panel_label": "a",
            "panel_id": "fig_3a",
        },
    )
    panel_b_text = Document(
        page_content="panel b caption",
        metadata={
            "modality": "figure_caption",
            "image_path": shared_path,
            "figure_id": "fig_3",
            "figure_group_id": "paper::fig::3",
            "panel_label": "b",
            "panel_id": "fig_3b",
        },
    )
    panel_b_image = Document(
        page_content="panel b image",
        metadata={
            "modality": "image",
            "image_path": shared_path,
            "figure_id": "fig_3",
            "figure_group_id": "paper::fig::3",
            "panel_label": "b",
            "panel_id": "fig_3b",
        },
    )

    merged = merge_multimodal_results(
        query="What does Fig. 3b show?",
        text_results=[text_chunk, panel_a, panel_b_text],
        figure_results=[],
        image_results=[panel_b_image],
        top_k=3,
        image_top_k=1,
        image_score_weight=0.35,
    )

    panel_positions = {
        str(document.metadata.get("panel_id")): idx
        for idx, document in enumerate(merged)
        if document.metadata.get("panel_id")
    }

    assert panel_positions["fig_3b"] < panel_positions["fig_3a"]
    panel_b = next(doc for doc in merged if doc.metadata.get("panel_id") == "fig_3b")
    assert panel_b.metadata["retrieval_channel"] == "hybrid_image"
    assert "retrieval_score" in panel_b.metadata


def test_merge_multimodal_results_keeps_panels_distinct_when_image_path_matches() -> None:
    shared_path = "/tmp/fig3.png"
    panel_a = Document(
        page_content="panel a caption",
        metadata={
            "modality": "figure_caption",
            "image_path": shared_path,
            "figure_id": "fig_3",
            "panel_label": "a",
            "panel_id": "fig_3a",
        },
    )
    panel_b = Document(
        page_content="panel b caption",
        metadata={
            "modality": "figure_caption",
            "image_path": shared_path,
            "figure_id": "fig_3",
            "panel_label": "b",
            "panel_id": "fig_3b",
        },
    )

    merged = merge_multimodal_results(
        query="Compare Fig. 3a and Fig. 3b.",
        text_results=[panel_a, panel_b],
        figure_results=[],
        image_results=[],
        top_k=2,
        image_top_k=1,
        image_score_weight=0.35,
    )

    panel_ids = [document.metadata.get("panel_id") for document in merged]
    assert panel_ids == ["fig_3a", "fig_3b"]
    assert len({document_key(document) for document in merged}) == 2
    assert {document.metadata.get("retrieval_channel") for document in merged} == {"text"}


def test_merge_multimodal_results_duplicate_text_and_figure_uses_figure_channel() -> None:
    shared_path = "/tmp/fig3.png"
    from_text_results = Document(
        page_content="figure match from text_results",
        metadata={
            "modality": "figure_caption",
            "image_path": shared_path,
            "figure_id": "fig_3",
            "panel_label": "b",
            "panel_id": "fig_3b",
        },
    )
    from_figure_results = Document(
        page_content="figure match from figure_results",
        metadata={
            "modality": "figure_caption",
            "image_path": shared_path,
            "figure_id": "fig_3",
            "panel_label": "b",
            "panel_id": "fig_3b",
        },
    )

    merged = merge_multimodal_results(
        query="What does Fig. 3b show?",
        text_results=[from_text_results],
        figure_results=[from_figure_results],
        image_results=[],
        top_k=1,
        image_top_k=1,
        image_score_weight=0.35,
    )

    assert len(merged) == 1
    assert merged[0].page_content == "figure match from figure_results"
    assert merged[0].metadata["retrieval_channel"] == "figure"
