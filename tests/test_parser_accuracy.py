from __future__ import annotations

# ruff: noqa: E402
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langchain_core.documents import Document

from backend.infrastructure.image_search.native_search import _is_chinese_clip
from backend.infrastructure.ingestion.chunking import split_documents
from backend.infrastructure.ingestion.extraction import enrich_documents
from backend.infrastructure.ingestion.loaders import (
    _extract_equation_variables,
    _extract_figure_refs,
    _extract_table_refs,
    _match_variable_meanings,
    load_file,
)

PARSER_SAMPLES = PROJECT_ROOT / "data" / "benchmark" / "parser_samples"


# ── Table parsing accuracy ───────────────────────────────────────────


class TableParsingAccuracyTests(unittest.TestCase):
    def test_html_table_headers_and_rows(self) -> None:
        if not (PARSER_SAMPLES / "html_table_case.md").exists():
            self.skipTest("parser sample not found")
        docs = load_file(PARSER_SAMPLES / "html_table_case.md")
        tables = [d for d in docs if d.metadata.get("modality") == "table"]
        self.assertEqual(len(tables), 1)
        t = tables[0]
        self.assertEqual(t.metadata["table_kind"], "matrix")
        self.assertEqual(t.metadata["table_header_depth"], 1)
        headers = t.metadata["table_headers"]
        self.assertIn("Material", headers)
        self.assertIn("Cycles", headers)
        self.assertEqual(t.metadata["table_row_count"], 1)
        rows = t.metadata["table_rows"]
        self.assertEqual(rows[0][0], "NaFePO4")

    def test_html_table_schema_field_mapping(self) -> None:
        if not (PARSER_SAMPLES / "html_table_case.md").exists():
            self.skipTest("parser sample not found")
        docs = load_file(PARSER_SAMPLES / "html_table_case.md")
        table = next(d for d in docs if d.metadata.get("modality") == "table")
        schema = table.metadata.get("table_schema", [])
        field_names = {col.get("field") for col in schema if col.get("field")}
        self.assertIn("material_name", field_names)
        self.assertIn("capacity_mAh_g", field_names)
        self.assertIn("retention_pct", field_names)
        self.assertIn("cycle_count", field_names)

    def test_html_table_unit_map(self) -> None:
        if not (PARSER_SAMPLES / "html_table_case.md").exists():
            self.skipTest("parser sample not found")
        docs = load_file(PARSER_SAMPLES / "html_table_case.md")
        table = next(d for d in docs if d.metadata.get("modality") == "table")
        unit_map = table.metadata.get("table_unit_map", {})
        self.assertIn("capacity_mAh_g", unit_map)

    def test_gfm_table_parsing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp) / "test.md"
            md.write_text(
                "| Material | Capacity (mAh/g) | Retention (%) |\n"
                "| --- | --- | --- |\n"
                "| NaFePO4 | 154 | 92 |\n"
                "| Na3V2(PO4)3 | 117 | 88 |\n",
                encoding="utf-8",
            )
            docs = load_file(md)
        tables = [d for d in docs if d.metadata.get("modality") == "table"]
        self.assertEqual(len(tables), 1)
        t = tables[0]
        self.assertEqual(t.metadata["table_kind"], "matrix")
        self.assertEqual(t.metadata["table_row_count"], 2)
        self.assertIn("Material", t.metadata["table_headers"])

    def test_key_value_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp) / "test.md"
            md.write_text(
                "<table>\n"
                "  <tr><td>Molecular weight of the synthesized compound was determined</td><td>156.8 g/mol which matches theoretical value</td></tr>\n"
                "  <tr><td>The observed color of the powder after calcination treatment</td><td>Dark green consistent with Fe3+ oxidation state</td></tr>\n"
                "</table>\n",
                encoding="utf-8",
            )
            docs = load_file(md)
        table = next(d for d in docs if d.metadata.get("modality") == "table")
        self.assertEqual(table.metadata["table_kind"], "key_value")

    def test_multi_row_header_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp) / "test.md"
            md.write_text(
                "<table>\n"
                "  <tr><th>Material</th><th>Performance</th></tr>\n"
                "  <tr><th>Sample</th><th>Capacity (mAh g-1)</th></tr>\n"
                "  <tr><td>NaFePO4</td><td>120</td></tr>\n"
                "</table>\n",
                encoding="utf-8",
            )
            docs = load_file(md)
        table = next(d for d in docs if d.metadata.get("modality") == "table")
        self.assertEqual(table.metadata["table_header_depth"], 2)

    def test_colspan_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp) / "test.md"
            md.write_text(
                "<table>\n"
                '  <tr><th>Material</th><th colspan="2">Electrochemical</th></tr>\n'
                "  <tr><th>Name</th><th>Capacity</th><th>Retention</th></tr>\n"
                "  <tr><td>NaFePO4</td><td>120</td><td>91</td></tr>\n"
                "</table>\n",
                encoding="utf-8",
            )
            docs = load_file(md)
        table = next(d for d in docs if d.metadata.get("modality") == "table")
        self.assertEqual(table.metadata["table_column_count"], 3)


# ── Figure group accuracy ────────────────────────────────────────────


class FigureGroupAccuracyTests(unittest.TestCase):
    def test_single_image_with_caption(self) -> None:
        if not (PARSER_SAMPLES / "figure_link_case.md").exists():
            self.skipTest("parser sample not found")
        docs = load_file(PARSER_SAMPLES / "figure_link_case.md")
        groups = [d for d in docs if d.metadata.get("modality") == "figure_group"]
        captions = [d for d in docs if d.metadata.get("modality") == "figure_caption"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(captions), 1)
        self.assertEqual(captions[0].metadata["figure_id"], "fig_2")
        self.assertEqual(captions[0].metadata["panel_label"], "a")

    def test_multi_panel_figure_group(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "images").mkdir()
            for name in ["fig3a.png", "fig3b.png", "fig3c.png"]:
                (root / "images" / name).touch()
            md = root / "paper.md"
            md.write_text(
                "# Results\n\n"
                "The cycling performance is shown in Fig. 3.\n\n"
                "![panel-a](images/fig3a.png)\n"
                "![panel-b](images/fig3b.png)\n"
                "![panel-c](images/fig3c.png)\n"
                "Figure 3. (a) Charge-discharge curves (b) cycling stability (c) rate capability.\n\n"
                "The results confirm stable performance.\n",
                encoding="utf-8",
            )
            docs = load_file(md)

        groups = [d for d in docs if d.metadata.get("modality") == "figure_group"]
        captions = [d for d in docs if d.metadata.get("modality") == "figure_caption"]
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(captions), 3)
        self.assertEqual(groups[0].metadata["figure_group_size"], 3)
        panel_labels = sorted(d.metadata.get("panel_label", "") for d in captions)
        self.assertEqual(panel_labels, ["a", "b", "c"])
        for cap in captions:
            self.assertEqual(cap.metadata["parent_figure_id"], "fig_3")

    def test_figure_previous_next_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "images").mkdir()
            (root / "images" / "fig1.png").touch()
            md = root / "paper.md"
            md.write_text(
                "The morphology was analyzed by SEM.\n\n"
                "![sem](images/fig1.png)\n"
                "Figure 1. SEM image of NaFePO4.\n\n"
                "The particles show uniform distribution.\n",
                encoding="utf-8",
            )
            docs = load_file(md)

        group = next(d for d in docs if d.metadata.get("modality") == "figure_group")
        self.assertIn("morphology", group.metadata.get("previous_context", ""))
        self.assertIn("particles", group.metadata.get("next_context", ""))


# ── Cross-ref extraction ─────────────────────────────────────────────


class CrossRefExtractionTests(unittest.TestCase):
    def test_figure_refs_english(self) -> None:
        refs = _extract_figure_refs("As shown in Fig. 2a and Figure 3, the results are clear.")
        self.assertIn("fig_2", refs)
        self.assertIn("fig_3", refs)

    def test_figure_refs_chinese(self) -> None:
        refs = _extract_figure_refs("如图3b所示，NaFePO4的循环性能优异。")
        self.assertIn("fig_3", refs)

    def test_table_refs_english(self) -> None:
        refs = _extract_table_refs("Table 1 and Table 2 summarize the results.")
        self.assertIn("table_1", refs)
        self.assertIn("table_2", refs)

    def test_table_refs_chinese(self) -> None:
        refs = _extract_table_refs("表1列出了所有样品的电化学性能。")
        self.assertIn("table_1", refs)

    def test_no_duplicate_refs(self) -> None:
        refs = _extract_figure_refs("Fig. 2 and Figure 2 show the same data.")
        self.assertEqual(refs, ["fig_2"])

    def test_text_block_stores_refs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp) / "test.md"
            md.write_text(
                "As shown in Fig. 2a and Table 1, NaFePO4 has excellent performance.\n",
                encoding="utf-8",
            )
            docs = load_file(md)
        text_docs = [d for d in docs if d.metadata.get("modality") == "text"]
        self.assertTrue(text_docs)
        self.assertIn("fig_2", text_docs[0].metadata.get("referenced_figures", []))
        self.assertIn("table_1", text_docs[0].metadata.get("referenced_tables", []))


# ── Equation variable extraction ─────────────────────────────────────


class EquationVariableExtractionTests(unittest.TestCase):
    def test_extract_basic_symbols(self) -> None:
        latex = r"\Delta E = E_{\mathrm{TS}} - E_{\mathrm{IS}}"
        variables = _extract_equation_variables(latex)
        self.assertTrue(any("Delta" in v for v in variables))
        self.assertTrue(any("E_" in v for v in variables))

    def test_extract_subscripted_symbols(self) -> None:
        latex = r"D_{Na^+} = \frac{R^2 T^2}{2 A^2 n^4 F^4 C^2 \sigma^2}"
        variables = _extract_equation_variables(latex)
        self.assertTrue(any("D_" in v for v in variables))
        self.assertTrue(any("sigma" in v for v in variables))

    def test_match_meanings_from_context(self) -> None:
        symbols = [r"\Delta E", r"E_{\mathrm{TS}}"]
        context = "The migration barrier is estimated with the following expression."
        meanings = _match_variable_meanings(symbols, context)
        self.assertTrue(any("barrier" in m.get("meaning", "").lower() for m in meanings))

    def test_match_meanings_default(self) -> None:
        symbols = [r"\sigma"]
        context = "Some unrelated text."
        meanings = _match_variable_meanings(symbols, context)
        self.assertEqual(len(meanings), 1)
        self.assertTrue(meanings[0]["meaning"])

    def test_equation_block_in_markdown(self) -> None:
        if not (PARSER_SAMPLES / "equation_case.md").exists():
            self.skipTest("parser sample not found")
        docs = load_file(PARSER_SAMPLES / "equation_case.md")
        eq_docs = [d for d in docs if d.metadata.get("modality") == "equation"]
        self.assertEqual(len(eq_docs), 1)
        eq = eq_docs[0]
        self.assertIn("equation_variables", eq.metadata)
        self.assertIn("equation_variable_meanings", eq.metadata)
        self.assertTrue(len(eq.metadata["equation_variables"]) > 0)
        self.assertTrue(any("Delta" in v for v in eq.metadata["equation_variables"]))

    def test_equation_preserves_context(self) -> None:
        if not (PARSER_SAMPLES / "equation_case.md").exists():
            self.skipTest("parser sample not found")
        docs = load_file(PARSER_SAMPLES / "equation_case.md")
        eq = next(d for d in docs if d.metadata.get("modality") == "equation")
        self.assertIn("migration barrier", eq.metadata.get("previous_context", "").lower())


# ── Chunking modality preservation ───────────────────────────────────


class ChunkingModalityTests(unittest.TestCase):
    def test_equation_chunk_has_variables(self) -> None:
        doc = Document(
            page_content=r"Equation: \Delta E = E_{TS} - E_{IS}",
            metadata={
                "modality": "equation",
                "equation_variables": [r"\Delta", "E_{TS}", "E_{IS}"],
                "equation_variable_meanings": [
                    {"symbol": r"\Delta E", "meaning": "energy barrier"},
                ],
                "previous_context": "The barrier is computed.",
                "next_context": "This explains diffusion.",
            },
        )
        chunks = split_documents([doc], chunk_size=200, chunk_overlap=20)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].metadata["modality"], "equation")
        self.assertIn("equation_context", chunks[0].metadata)

    def test_table_and_figure_not_split(self) -> None:
        docs = [
            Document(page_content="x" * 2000, metadata={"modality": "table"}),
            Document(page_content="y" * 2000, metadata={"modality": "figure_caption"}),
        ]
        chunks = split_documents(docs, chunk_size=500, chunk_overlap=50)
        self.assertEqual(len(chunks), 2)


# ── Image embedding utilities ────────────────────────────────────────


class VLMUtilityTests(unittest.TestCase):
    def test_is_chinese_clip(self) -> None:
        self.assertTrue(_is_chinese_clip("OFA-Sys/chinese-clip-vit-base-patch16"))
        self.assertTrue(_is_chinese_clip("some/Chinese-CLIP-large"))
        self.assertFalse(_is_chinese_clip("openai/clip-vit-base-patch32"))


# ── Extraction integration ───────────────────────────────────────────


class ExtractionAccuracyTests(unittest.TestCase):
    def test_table_row_extraction_with_schema(self) -> None:
        doc = Document(
            page_content="Material=NaFePO4; Capacity=154; Retention=92; Cycles=500.",
            metadata={
                "modality": "table",
                "source_name": "paper.md",
                "source": "/tmp/paper.md",
                "table_id": "table_1",
                "table_kind": "matrix",
                "table_headers": ["Material", "Capacity (mAh g-1)", "Retention (%)", "Cycles"],
                "table_rows": [["NaFePO4", "154", "92", "500"]],
                "table_schema": [
                    {"index": 0, "header": "Material", "field": "material_name"},
                    {"index": 1, "header": "Capacity (mAh g-1)", "field": "capacity_mAh_g", "unit": "mAh g-1"},
                    {"index": 2, "header": "Retention (%)", "field": "retention_pct"},
                    {"index": 3, "header": "Cycles", "field": "cycle_count"},
                ],
            },
        )
        _, rows = enrich_documents([doc])
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["material_name"], "NaFePO4")
        self.assertEqual(r["capacity_mAh_g"], 154.0)
        self.assertEqual(r["retention_pct"], 92.0)
        self.assertEqual(r["cycle_count"], 500)

    def test_text_chunk_formula_extraction(self) -> None:
        doc = Document(
            page_content="NaFePO4 delivers a reversible capacity of 120 mAh g-1 with 91% retention after 100 cycles.",
            metadata={"modality": "text", "source_name": "paper.md"},
        )
        enriched, _ = enrich_documents([doc])
        meta = enriched[0].metadata
        self.assertIn("NaFePO4", meta.get("formulas", []))
        self.assertEqual(meta.get("max_capacity_mAh_g"), 120.0)


# ── End-to-end pipeline test ─────────────────────────────────────────


class EndToEndPipelineTest(unittest.TestCase):
    def test_full_pipeline_mixed_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "images").mkdir()
            (root / "images" / "fig1.png").touch()
            md = root / "paper.md"
            md.write_text(
                "# Introduction\n\n"
                "Sodium-ion batteries are promising energy storage devices.\n\n"
                "# Methods\n\n"
                "The migration barrier is estimated with the following expression.\n\n"
                "$$\n"
                r"\Delta E = E_{\mathrm{TS}} - E_{\mathrm{IS}}"
                "\n$$\n\n"
                "This relation is used to compare sodium diffusion paths.\n\n"
                "# Results\n\n"
                "As shown in Fig. 1, NaFePO4 exhibits excellent cycling.\n\n"
                "![sem](images/fig1.png)\n"
                "Figure 1. SEM image of NaFePO4 cathode.\n\n"
                "| Material | Capacity (mAh g-1) | Retention (%) |\n"
                "| --- | --- | --- |\n"
                "| NaFePO4 | 154 | 92 |\n",
                encoding="utf-8",
            )
            docs = load_file(md)

        modalities = {d.metadata.get("modality") for d in docs}
        self.assertIn("text", modalities)
        self.assertIn("equation", modalities)
        self.assertIn("figure_group", modalities)
        self.assertIn("figure_caption", modalities)
        self.assertIn("table", modalities)

        eq = next(d for d in docs if d.metadata.get("modality") == "equation")
        self.assertTrue(eq.metadata.get("equation_variables"))

        table = next(d for d in docs if d.metadata.get("modality") == "table")
        self.assertEqual(table.metadata["table_kind"], "matrix")

        fig = next(d for d in docs if d.metadata.get("modality") == "figure_caption")
        self.assertEqual(fig.metadata["figure_id"], "fig_1")

        chunks = split_documents(docs, chunk_size=500, chunk_overlap=50)
        self.assertTrue(len(chunks) >= len(docs))

        enriched, extraction = enrich_documents(chunks)
        self.assertTrue(len(extraction) > 0)


if __name__ == "__main__":
    unittest.main()
