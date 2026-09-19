from __future__ import annotations

import logging
from pathlib import Path

from backend.application.export.service import ExportService


def test_export_service_streams_jsonl_from_processed_dir(tmp_path: Path) -> None:
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()
    jsonl_path = processed_dir / "extraction_preview.jsonl"
    jsonl_path.write_text('{"paper_id": "p1"}\n', encoding="utf-8")

    service = ExportService(processed_dir=processed_dir)

    chunks = list(service.export_jsonl())

    assert b"paper_id" in b"".join(chunks)


def test_export_service_builds_csv_rows_from_jsonl(tmp_path: Path) -> None:
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()
    jsonl_path = processed_dir / "extraction_preview.jsonl"
    jsonl_path.write_text('{"paper_id": "p1", "formulas": ["NaFePO4"]}\n', encoding="utf-8")

    service = ExportService(processed_dir=processed_dir)

    chunks = list(service.export_csv())
    payload = "".join(chunks)

    assert "paper_id" in payload
    assert '"NaFePO4"' in payload


def test_export_service_escapes_formula_like_csv_cells(tmp_path: Path) -> None:
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()
    jsonl_path = processed_dir / "extraction_preview.jsonl"
    jsonl_path.write_text(
        '{"paper_id": "p1", "note": "=HYPERLINK(\\"http://attacker\\")", "minus": "-10"}\n',
        encoding="utf-8",
    )

    service = ExportService(processed_dir=processed_dir)

    payload = "".join(service.export_csv())

    assert "'=HYPERLINK" in payload
    assert "'-10" in payload


def test_export_service_escapes_formula_like_csv_cells_after_leading_whitespace(
    tmp_path: Path,
) -> None:
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()
    jsonl_path = processed_dir / "extraction_preview.jsonl"
    jsonl_path.write_text('{"paper_id": "p1", "note": " \\t@SUM(1,2)"}\n', encoding="utf-8")

    service = ExportService(processed_dir=processed_dir)

    payload = "".join(service.export_csv())

    assert "' \t@SUM" in payload


def test_export_service_raises_file_not_found_when_jsonl_missing(tmp_path: Path) -> None:
    service = ExportService(processed_dir=tmp_path)

    try:
        list(service.export_jsonl())
    except FileNotFoundError as exc:
        assert str(exc) == "extraction_preview.jsonl 不存在，请先运行 build_index。"
    else:
        raise AssertionError("Expected FileNotFoundError")


def test_export_service_raises_value_error_when_csv_records_empty(tmp_path: Path) -> None:
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()
    (processed_dir / "extraction_preview.jsonl").write_text("", encoding="utf-8")
    service = ExportService(processed_dir=processed_dir)

    try:
        list(service.export_csv())
    except ValueError as exc:
        assert str(exc) == "抽取记录为空。"
    else:
        raise AssertionError("Expected ValueError")


def test_export_service_skips_bad_jsonl_lines_with_warning(caplog, tmp_path: Path) -> None:
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()
    (processed_dir / "extraction_preview.jsonl").write_text(
        "\n".join(
            [
                '{"paper_id": "p1", "formulas": ["NaFePO4"]}',
                '{"paper_id": ',
                '{"paper_id": "p2", "meta": {"source": "paper-b"}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    service = ExportService(processed_dir=processed_dir)

    with caplog.at_level(logging.WARNING):
        payload = "".join(service.export_csv())

    assert "paper_id" in payload
    assert "p1" in payload
    assert "p2" in payload
    assert '"NaFePO4"' in payload
    assert '"{""source"": ""paper-b""}"' in payload
    assert any("跳过损坏 JSONL 行" in record.message for record in caplog.records)
