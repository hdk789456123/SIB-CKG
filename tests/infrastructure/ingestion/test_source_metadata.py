from __future__ import annotations

import json
from pathlib import Path

from backend.infrastructure.ingestion.source_metadata import resolve_source_display_metadata


def _write_jsonl(path: Path, records: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(record, ensure_ascii=False) for record in records) + "\n",
        encoding="utf-8",
    )


def test_resolve_source_display_metadata_prefers_pdf_metadata_title(tmp_path: Path) -> None:
    raw_dir = tmp_path / "data" / "raw"
    processed_dir = tmp_path / "data" / "processed"
    raw_dir.mkdir(parents=True)
    pdf = raw_dir / "1-s2.0-S0008622320306394-main.pdf"
    pdf.write_text("stub", encoding="utf-8")
    _write_jsonl(
        processed_dir / "pdf_audit_report.jsonl",
        [
            {
                "path": "1-s2.0-S0008622320306394-main.pdf",
                "file_name": "1-s2.0-S0008622320306394-main.pdf",
                "sha256": "abc123",
                "metadata_title": "A 3D porous honeycomb carbon as Na-ion battery anode material",
            }
        ],
    )

    metadata = resolve_source_display_metadata(pdf, source_dir=raw_dir, processed_dir=processed_dir)

    assert metadata["display_name"] == "A 3D porous honeycomb carbon as Na-ion battery anode material"
    assert metadata["source_title"] == "A 3D porous honeycomb carbon as Na-ion battery anode material"
    assert metadata["source_name"] == "A 3D porous honeycomb carbon as Na-ion battery anode material"
    assert metadata["original_source_name"] == "1-s2.0-S0008622320306394-main.pdf"
    assert metadata["source_sha256"] == "abc123"


def test_resolve_source_display_metadata_maps_mineru_full_md_back_to_original_pdf(tmp_path: Path) -> None:
    raw_dir = tmp_path / "data" / "raw"
    processed_dir = tmp_path / "data" / "processed"
    mineru_dir = processed_dir / "mineru" / "doc-abc123"
    raw_dir.mkdir(parents=True)
    mineru_dir.mkdir(parents=True)
    pdf = raw_dir / "s41467-020-12345.pdf"
    pdf.write_text("stub", encoding="utf-8")
    full_md = mineru_dir / "full.md"
    full_md.write_text("# Parsed paper\n", encoding="utf-8")

    (processed_dir / "mineru" / "manifest.json").write_text(
        json.dumps(
            {
                "version": 1,
                "files": {
                    str(pdf.resolve()): {
                        "sha256": "def456",
                        "status": "done",
                        "output_md": str(full_md.resolve()),
                    }
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    _write_jsonl(
        processed_dir / "pdf_audit_report.jsonl",
        [
            {
                "path": "s41467-020-12345.pdf",
                "file_name": "s41467-020-12345.pdf",
                "sha256": "def456",
                "metadata_title": "Layered oxide cathodes for sodium-ion batteries",
            }
        ],
    )

    metadata = resolve_source_display_metadata(full_md, source_dir=raw_dir, processed_dir=processed_dir)

    assert metadata["display_name"] == "Layered oxide cathodes for sodium-ion batteries"
    assert metadata["source_name"] == "Layered oxide cathodes for sodium-ion batteries"
    assert metadata["original_source_name"] == "s41467-020-12345.pdf"
    assert metadata["original_source"] == str(pdf.resolve())
    assert metadata["source_sha256"] == "def456"


def test_resolve_source_display_metadata_keeps_current_name_without_audit_report(tmp_path: Path) -> None:
    raw_dir = tmp_path / "data" / "raw"
    processed_dir = tmp_path / "data" / "processed"
    raw_dir.mkdir(parents=True)
    source = raw_dir / "paper.md"
    source.write_text("# Paper\n", encoding="utf-8")

    metadata = resolve_source_display_metadata(source, source_dir=raw_dir, processed_dir=processed_dir)

    assert metadata["display_name"] == "paper.md"
    assert metadata["source_name"] == "paper.md"
    assert metadata["source_title"] == ""
    assert metadata["original_source_name"] == "paper.md"
    assert metadata["original_source"] == str(source.resolve())
