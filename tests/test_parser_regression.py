from __future__ import annotations

# ruff: noqa: E402
import sys
import tempfile
import unittest
from pathlib import Path

from langchain_core.documents import Document

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion import chunking as chunking_module
from backend.infrastructure.ingestion.chunking import split_documents
from backend.infrastructure.ingestion.extraction import enrich_documents
from backend.infrastructure.ingestion.loaders import load_file


class ChunkingRegressionTests(unittest.TestCase):
    def test_split_documents_preserves_multimodal_context_boundaries(self) -> None:
        docs = [
            Document(
                page_content="Equation: x+y=z",
                metadata={
                    "modality": "equation",
                    "previous_context": "The diffusion barrier is shown below.",
                    "next_context": "This explains the electrochemical trend.",
                },
            ),
            Document(
                page_content="Table content: Material=NaFePO4; Capacity=120.",
                metadata={
                    "modality": "table",
                    "previous_context": "Table 1 compares sodium cathodes.",
                    "next_context": "NaFePO4 is the best sample.",
                },
            ),
            Document(
                page_content="Shared figure caption: Electrochemical performance.",
                metadata={
                    "modality": "figure_group",
                    "previous_context": "As shown in Fig. 2a, NaFePO4 is stable.",
                    "next_context": "The curve confirms low fading.",
                },
            ),
        ]

        chunks = split_documents(docs, chunk_size=80, chunk_overlap=10)

        equation_chunk = next(chunk for chunk in chunks if chunk.metadata.get("modality") == "equation")
        table_chunk = next(chunk for chunk in chunks if chunk.metadata.get("modality") == "table")
        figure_group_chunk = next(chunk for chunk in chunks if chunk.metadata.get("modality") == "figure_group")

        self.assertEqual(equation_chunk.metadata["equation_context"]["previous"], "The diffusion barrier is shown below.")
        self.assertEqual(table_chunk.metadata["table_context"]["next"], "NaFePO4 is the best sample.")
        self.assertEqual(figure_group_chunk.metadata["figure_context"]["previous"], "As shown in Fig. 2a, NaFePO4 is stable.")


class ExtractionRegressionTests(unittest.TestCase):
    def test_extraction_uses_structural_context_for_material_records(self) -> None:
        table_doc = Document(
            page_content="Table content: Material=NaFePO4; Capacity=120; Retention=91; Cycles=100.",
            metadata={
                "modality": "table",
                "source_name": "paper.md",
                "source": "/tmp/paper.md",
                "table_id": "table_1",
                "table_kind": "matrix",
                "table_headers": ["Material", "Capacity", "Retention", "Cycles"],
                "table_rows": [["NaFePO4", "120", "91", "100"]],
                "table_schema": [
                    {"index": 0, "header": "Material", "field": "material_name"},
                    {"index": 1, "header": "Capacity", "field": "capacity_mAh_g"},
                    {"index": 2, "header": "Retention", "field": "retention_pct"},
                    {"index": 3, "header": "Cycles", "field": "cycle_count"},
                ],
                "previous_context": "As summarized in Table 1, NaFePO4 has stable cycling.",
                "next_context": "The cathode retains 91% after 100 cycles.",
                "referenced_figures": ["fig_2"],
                "referenced_tables": ["table_1"],
            },
        )

        _, rows = enrich_documents([table_doc])

        row = rows[0]
        self.assertEqual(row["source_name"], "paper.md")
        self.assertEqual(row["evidence_modality"], "table")
        self.assertEqual(row["context_window"]["previous"], "As summarized in Table 1, NaFePO4 has stable cycling.")
        self.assertEqual(row["context_window"]["next"], "The cathode retains 91% after 100 cycles.")
        self.assertEqual(row["referenced_figures"], ["fig_2"])


class LoaderFixtureRegressionTests(unittest.TestCase):
    def test_loader_fixture_keeps_figure_panel_and_table_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            fixture = root / "fixture.md"
            (root / "images").mkdir()
            (root / "images" / "fig2a.png").touch()
            fixture.write_text(
                "# Results\n"
                "As shown in Fig. 2a, NaFePO4 has stable cycling.\n\n"
                "![panel-a](images/fig2a.png)\n"
                "Figure 2. Electrochemical performance of NaFePO4.\n\n"
                "| Material | Capacity (mAh g-1) | Retention (%) | Cycles |\n"
                "| --- | --- | --- | --- |\n"
                "| NaFePO4 | 120 | 91 | 100 |\n",
                encoding="utf-8",
            )

            docs = load_file(fixture)

        figure_doc = next(doc for doc in docs if doc.metadata.get("modality") == "figure_caption")
        table_doc = next(doc for doc in docs if doc.metadata.get("modality") == "table")
        self.assertEqual(figure_doc.metadata["panel_label"], "a")
        self.assertTrue(any(column.get("field") == "capacity_mAh_g" for column in table_doc.metadata["table_schema"]))


class ChunkingSourceRegressionTests(unittest.TestCase):
    def test_chunking_module_defines_stable_chunk_id_once(self) -> None:
        source_text = Path(chunking_module.__file__).read_text(encoding="utf-8")
        self.assertEqual(source_text.count("def _stable_chunk_id("), 1)


if __name__ == "__main__":
    unittest.main()
