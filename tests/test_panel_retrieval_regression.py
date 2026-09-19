from __future__ import annotations

import unittest

from langchain_core.documents import Document

from backend.infrastructure.retrieval.citations import build_citations_tool
from backend.infrastructure.retrieval.multimodal import document_key, modality_bonus


class RetrievalPanelRegressionTests(unittest.TestCase):
    def test_doc_key_distinguishes_panel_records_on_same_image(self) -> None:
        shared_path = "/tmp/fig3.png"
        panel_a = Document(
            page_content="panel a caption",
            metadata={
                "modality": "figure_caption",
                "image_path": shared_path,
                "figure_id": "fig_3",
                "panel_id": "fig_3a",
            },
        )
        panel_b = Document(
            page_content="panel b caption",
            metadata={
                "modality": "figure_caption",
                "image_path": shared_path,
                "figure_id": "fig_3",
                "panel_id": "fig_3b",
            },
        )

        self.assertNotEqual(document_key(panel_a), document_key(panel_b))

    def test_panel_reference_bonus_prefers_matching_panel(self) -> None:
        query = "What does Fig. 3b show?"
        referenced_figures = frozenset({"fig_3"})
        referenced_panels = frozenset({"fig_3b"})

        panel_a = Document(
            page_content="panel a caption",
            metadata={
                "modality": "figure_caption",
                "figure_id": "fig_3",
                "panel_id": "fig_3a",
            },
        )
        panel_b = Document(
            page_content="panel b caption",
            metadata={
                "modality": "figure_caption",
                "figure_id": "fig_3",
                "panel_id": "fig_3b",
            },
        )
        figure_group = Document(
            page_content="shared figure group",
            metadata={
                "modality": "figure_group",
                "figure_id": "fig_3",
                "panel_ids": ["fig_3a", "fig_3b"],
            },
        )

        bonus_a = modality_bonus(panel_a, query, referenced_figures, referenced_panels)
        bonus_b = modality_bonus(panel_b, query, referenced_figures, referenced_panels)
        group_bonus = modality_bonus(figure_group, query, referenced_figures, referenced_panels)

        self.assertGreater(bonus_b, bonus_a)
        self.assertGreater(group_bonus, bonus_a)


class CitationPanelRegressionTests(unittest.TestCase):
    def test_build_citations_tool_preserves_panel_level_entries(self) -> None:
        docs = [
            Document(
                page_content="panel a caption",
                metadata={
                    "source_name": "paper.md",
                    "modality": "figure_caption",
                    "figure_id": "fig_3",
                    "figure_group_id": "paper::fig::3",
                    "panel_label": "a",
                    "panel_id": "fig_3a",
                    "image_path": "/tmp/fig3.png",
                },
            ),
            Document(
                page_content="panel b caption",
                metadata={
                    "source_name": "paper.md",
                    "modality": "figure_caption",
                    "figure_id": "fig_3",
                    "figure_group_id": "paper::fig::3",
                    "panel_label": "b",
                    "panel_id": "fig_3b",
                    "image_path": "/tmp/fig3.png",
                },
            ),
        ]

        citations = build_citations_tool(docs)

        self.assertEqual(len(citations), 2)
        self.assertEqual(citations[0]["panel_id"], "fig_3a")
        self.assertEqual(citations[1]["panel_id"], "fig_3b")


if __name__ == "__main__":
    unittest.main()
