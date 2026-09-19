from __future__ import annotations

from pathlib import Path

from backend.infrastructure.ingestion.loaders import load_file


def test_backend_loader_keeps_equation_variable_metadata(tmp_path: Path) -> None:
    sample = tmp_path / "paper.md"
    sample.write_text("# Title\n\n$$\n\\Delta G = E_{TS} - E_{IS}\n$$\n", encoding="utf-8")

    docs = load_file(sample)
    equation_docs = [doc for doc in docs if doc.metadata.get("modality") == "equation"]

    assert equation_docs
    assert equation_docs[0].metadata.get("equation_variables")
