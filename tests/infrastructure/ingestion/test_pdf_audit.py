from __future__ import annotations

import json
from pathlib import Path

from backend.infrastructure.ingestion.pdf_audit import (
    PdfAuditRecord,
    PdfAuditRules,
    detect_duplicates,
    evaluate_record,
    load_pdf_audit_rules,
    summarize_records,
)


def _record(**overrides: object) -> PdfAuditRecord:
    values = {
        "path": "paper.pdf",
        "file_name": "paper.pdf",
        "size_mb": 1.0,
        "sha256": "hash-1",
        "page_count": 10,
        "is_encrypted": False,
        "is_corrupt": False,
        "metadata_title": "Sodium cathode paper",
        "text_chars_sampled": 5000,
        "text_chars_per_page": 500.0,
        "table_count_sampled": 2,
        "image_count_sampled": 4,
        "has_doi": True,
        "has_abstract": True,
        "has_references": True,
        "battery_keyword_hits": 3,
        "status": "ok",
        "recommendation": "parse",
        "reasons": [],
    }
    values.update(overrides)
    return PdfAuditRecord(**values)


def test_load_pdf_audit_rules_uses_defaults_when_file_missing(tmp_path: Path) -> None:
    rules = load_pdf_audit_rules(tmp_path / "missing.json")

    assert rules.max_size_mb == 200
    assert rules.max_pages == 600
    assert "sodium-ion" in rules.battery_keywords


def test_load_pdf_audit_rules_reads_user_config(tmp_path: Path) -> None:
    rules_path = tmp_path / "rules.json"
    rules_path.write_text(
        json.dumps({"max_size_mb": 10, "max_pages": 20, "battery_keywords": ["custom"]}),
        encoding="utf-8",
    )

    rules = load_pdf_audit_rules(rules_path)

    assert rules.max_size_mb == 10
    assert rules.max_pages == 20
    assert rules.battery_keywords == ["custom"]


def test_evaluate_record_marks_too_large_before_text_warnings() -> None:
    record = _record(size_mb=250, text_chars_per_page=1, text_chars_sampled=1)

    evaluated = evaluate_record(record, PdfAuditRules())

    assert evaluated.status == "too_large"
    assert evaluated.recommendation == "skip_too_large"
    assert "size exceeds 200 MB" in evaluated.reasons


def test_evaluate_record_marks_likely_scanned_for_low_text_density() -> None:
    record = _record(text_chars_per_page=5, text_chars_sampled=20)

    evaluated = evaluate_record(record, PdfAuditRules())

    assert evaluated.status == "likely_scanned"
    assert evaluated.recommendation == "ocr"


def test_evaluate_record_marks_off_topic_when_battery_keywords_missing() -> None:
    record = _record(battery_keyword_hits=0, has_doi=True, has_abstract=True, has_references=True)

    evaluated = evaluate_record(record, PdfAuditRules())

    assert evaluated.status == "off_topic"
    assert evaluated.recommendation == "review"


def test_detect_duplicates_marks_sha256_duplicates_and_same_name() -> None:
    records = [
        _record(path="a/paper.pdf", file_name="paper.pdf", sha256="same"),
        _record(path="b/paper.pdf", file_name="paper.pdf", sha256="same"),
        _record(path="c/paper.pdf", file_name="paper.pdf", sha256="different"),
    ]

    updated = detect_duplicates(records)

    by_path = {record.path: record for record in updated}
    assert by_path["a/paper.pdf"].status == "duplicate"
    assert by_path["b/paper.pdf"].status == "duplicate"
    assert by_path["c/paper.pdf"].status == "same_name"


def test_summarize_records_counts_recommendations_and_estimated_batches() -> None:
    summary = summarize_records(
        [
            _record(recommendation="parse"),
            _record(path="ocr.pdf", recommendation="ocr", status="likely_scanned"),
            _record(path="dup.pdf", recommendation="skip_duplicate", status="duplicate"),
        ],
        mineru_batch_size=2,
    )

    assert summary["total"] == 3
    assert summary["recommendation_counts"]["parse"] == 1
    assert summary["recommendation_counts"]["ocr"] == 1
    assert summary["status_counts"]["duplicate"] == 1
    assert summary["estimated_mineru_batches"] == 1


def test_audit_pdf_file_builds_record_from_extractor_result(monkeypatch, tmp_path: Path) -> None:
    from backend.infrastructure.ingestion import pdf_audit
    from backend.infrastructure.ingestion.pdf_audit import PdfExtractionResult, audit_pdf_file

    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF fake")

    monkeypatch.setattr(pdf_audit, "sha256_file", lambda path: "hash")
    monkeypatch.setattr(
        pdf_audit,
        "extract_pdf_features",
        lambda path, rules: PdfExtractionResult(
            page_count=12,
            is_encrypted=False,
            is_corrupt=False,
            metadata_title="Na cathode",
            sampled_text=("Abstract sodium-ion cathode DOI 10.1000/test References " * 20),
            table_count_sampled=2,
            image_count_sampled=3,
            error="",
        ),
    )

    record = audit_pdf_file(pdf, source_dir=tmp_path, rules=PdfAuditRules())

    assert record.path == "paper.pdf"
    assert record.file_name == "paper.pdf"
    assert record.page_count == 12
    assert record.has_doi is True
    assert record.has_abstract is True
    assert record.has_references is True
    assert record.battery_keyword_hits >= 1
    assert record.recommendation == "parse"


def test_audit_pdf_directory_detects_duplicates_after_evaluation(monkeypatch, tmp_path: Path) -> None:
    from backend.infrastructure.ingestion import pdf_audit
    from backend.infrastructure.ingestion.pdf_audit import PdfExtractionResult, audit_pdf_directory

    first = tmp_path / "a.pdf"
    second = tmp_path / "nested" / "a-copy.pdf"
    second.parent.mkdir()
    first.write_bytes(b"same")
    second.write_bytes(b"same")

    monkeypatch.setattr(
        pdf_audit,
        "extract_pdf_features",
        lambda path, rules: PdfExtractionResult(
            page_count=1,
            is_encrypted=False,
            is_corrupt=False,
            metadata_title="",
            sampled_text="Abstract sodium-ion cathode DOI 10.1000/test References",
            table_count_sampled=0,
            image_count_sampled=0,
            error="",
        ),
    )

    records = audit_pdf_directory(tmp_path, PdfAuditRules())

    assert len(records) == 2
    assert {record.status for record in records} == {"duplicate"}


def test_write_csv_and_jsonl_reports(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.pdf_audit import write_csv_report, write_jsonl_report

    records = [_record(path="paper.pdf", reasons=["reason one"])]
    csv_path = tmp_path / "report.csv"
    jsonl_path = tmp_path / "report.jsonl"

    write_csv_report(records, csv_path)
    write_jsonl_report(records, jsonl_path)

    assert "paper.pdf" in csv_path.read_text(encoding="utf-8")
    assert "reason one" in csv_path.read_text(encoding="utf-8")
    payload = json.loads(jsonl_path.read_text(encoding="utf-8").strip())
    assert payload["path"] == "paper.pdf"
    assert payload["reasons"] == ["reason one"]


def test_render_html_report_is_offline_interactive_and_escapes_values(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.pdf_audit import write_html_report

    records = [
        _record(
            path="<script>alert(1)</script>.pdf",
            file_name="<script>alert(1)</script>.pdf",
            metadata_title="<b>bad</b>",
            recommendation="parse",
        )
    ]
    summary = summarize_records(records, mineru_batch_size=100)
    html_path = tmp_path / "report.html"

    write_html_report(records, summary, html_path, source_dir=Path("data/raw"), rules=PdfAuditRules())

    text = html_path.read_text(encoding="utf-8")
    assert "PDF Audit Report" in text
    assert "filterStatus" in text
    assert "sortTable" in text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;.pdf" in text
    assert "<script>alert(1)</script>" not in text
    assert "https://" not in text


def test_audit_pdf_file_skips_feature_extraction_when_file_exceeds_size_limit(monkeypatch, tmp_path: Path) -> None:
    from backend.infrastructure.ingestion import pdf_audit
    from backend.infrastructure.ingestion.pdf_audit import audit_pdf_file

    pdf = tmp_path / "huge.pdf"
    pdf.write_bytes(b"0123456789")

    def fail_extract(path: Path, rules: PdfAuditRules):
        raise AssertionError("too-large PDFs should not be parsed by pypdf/pdfplumber")

    monkeypatch.setattr(pdf_audit, "sha256_file", lambda path: "hash")
    monkeypatch.setattr(pdf_audit, "extract_pdf_features", fail_extract)

    record = audit_pdf_file(pdf, source_dir=tmp_path, rules=PdfAuditRules(max_size_mb=0))

    assert record.status == "too_large"
    assert record.recommendation == "skip_too_large"


def test_write_csv_report_escapes_formula_like_cells(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.pdf_audit import write_csv_report

    csv_path = tmp_path / "report.csv"
    write_csv_report(
        [
            _record(
                path="=HYPERLINK(\"http://evil\")",
                file_name="+evil.pdf",
                metadata_title="@cmd",
                reasons=["-bad"],
            )
        ],
        csv_path,
    )

    text = csv_path.read_text(encoding="utf-8")
    assert "'=HYPERLINK" in text
    assert "'+evil.pdf" in text
    assert "'@cmd" in text
    assert "'-bad" in text


def test_load_pdf_audit_rules_rejects_invalid_types_and_ranges(tmp_path: Path) -> None:
    rules_path = tmp_path / "bad-rules.json"
    rules_path.write_text(json.dumps({"sample_first_pages": 1000}), encoding="utf-8")

    try:
        load_pdf_audit_rules(rules_path)
    except ValueError as exc:
        assert "sample_first_pages" in str(exc)
    else:
        raise AssertionError("invalid rule file should raise ValueError")
