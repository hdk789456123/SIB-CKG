from __future__ import annotations

import json
from pathlib import Path

from scripts import audit_pdfs


def test_audit_pdfs_cli_writes_reports_with_mocked_audit(monkeypatch, tmp_path: Path) -> None:
    source_dir = tmp_path / "raw"
    output_dir = tmp_path / "processed"
    rules_path = tmp_path / "rules.json"
    source_dir.mkdir()
    rules_path.write_text(json.dumps({"max_size_mb": 200}), encoding="utf-8")

    from backend.infrastructure.ingestion.pdf_audit import PdfAuditRecord

    record = PdfAuditRecord(
        path="paper.pdf",
        file_name="paper.pdf",
        size_mb=1.0,
        sha256="hash",
        page_count=1,
        is_encrypted=False,
        is_corrupt=False,
        metadata_title="title",
        text_chars_sampled=1000,
        text_chars_per_page=1000.0,
        table_count_sampled=0,
        image_count_sampled=0,
        has_doi=True,
        has_abstract=True,
        has_references=True,
        battery_keyword_hits=1,
        status="ok",
        recommendation="parse",
        reasons=[],
    )

    monkeypatch.setattr(audit_pdfs, "audit_pdf_directory", lambda source_dir, rules, max_files=None: [record])

    exit_code = audit_pdfs.main([
        "--source-dir", str(source_dir),
        "--output-dir", str(output_dir),
        "--rules", str(rules_path),
    ])

    assert exit_code == 0
    assert (output_dir / "pdf_audit_report.html").exists()
    assert (output_dir / "pdf_audit_report.csv").exists()
    assert (output_dir / "pdf_audit_report.jsonl").exists()


def test_audit_pdfs_cli_supports_custom_output_paths(monkeypatch, tmp_path: Path) -> None:
    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    html = tmp_path / "custom.html"
    csv = tmp_path / "custom.csv"
    jsonl = tmp_path / "custom.jsonl"

    monkeypatch.setattr(audit_pdfs, "audit_pdf_directory", lambda source_dir, rules, max_files=None: [])

    exit_code = audit_pdfs.main([
        "--source-dir", str(source_dir),
        "--html", str(html),
        "--csv", str(csv),
        "--jsonl", str(jsonl),
    ])

    assert exit_code == 0
    assert html.exists()
    assert csv.exists()
    assert jsonl.exists()
