from __future__ import annotations

import contextlib
import json
import re
from pathlib import Path
from typing import Any

_WHITESPACE = re.compile(r"\s+")


def _clean_title(value: object) -> str:
    if not isinstance(value, str):
        return ""
    title = _WHITESPACE.sub(" ", value).strip()
    if title.lower() in {"untitled", "unknown", "none", "null"}:
        return ""
    return title


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)
    return records


def _load_pdf_audit_index(report_path: Path, source_dir: Path) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    by_file_name: dict[str, list[dict[str, Any]]] = {}
    for record in _read_jsonl(report_path):
        file_name = str(record.get("file_name") or "")
        relative_path = str(record.get("path") or "")
        sha256 = str(record.get("sha256") or "")
        if relative_path:
            index[relative_path] = record
            index[str((source_dir / relative_path).resolve())] = record
        if file_name:
            by_file_name.setdefault(file_name, []).append(record)
        if sha256:
            index[f"sha256:{sha256}"] = record

    for file_name, records in by_file_name.items():
        if len(records) == 1:
            index[f"file_name:{file_name}"] = records[0]
    return index


def _load_mineru_output_index(manifest_path: Path) -> dict[str, dict[str, str]]:
    if not manifest_path.exists():
        return {}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    files = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(files, dict):
        return {}

    output_index: dict[str, dict[str, str]] = {}
    for original_source, record in files.items():
        if not isinstance(record, dict):
            continue
        output_md = str(record.get("output_md") or "")
        if not output_md:
            continue
        output_index[str(Path(output_md).resolve())] = {
            "original_source": str(Path(original_source).resolve()),
            "original_source_name": Path(original_source).name,
            "source_sha256": str(record.get("sha256") or ""),
        }
    return output_index


def _find_audit_record(
    *,
    audit_index: dict[str, dict[str, Any]],
    original_source: Path,
    source_dir: Path,
    source_sha256: str,
) -> dict[str, Any] | None:
    keys = [str(original_source.resolve())]
    with contextlib.suppress(ValueError):
        keys.append(str(original_source.resolve().relative_to(source_dir.resolve())))
    if source_sha256:
        keys.append(f"sha256:{source_sha256}")
    keys.append(f"file_name:{original_source.name}")
    for key in keys:
        record = audit_index.get(key)
        if record is not None:
            return record
    return None


def resolve_source_display_metadata(
    source_path: Path,
    *,
    source_dir: Path,
    processed_dir: Path,
) -> dict[str, str]:
    source_path = source_path.resolve()
    source_dir = source_dir.resolve()
    processed_dir = processed_dir.resolve()

    mineru_index = _load_mineru_output_index(processed_dir / "mineru" / "manifest.json")
    mineru_record = mineru_index.get(str(source_path))
    if mineru_record is not None:
        original_source = Path(mineru_record["original_source"]).resolve()
        original_source_name = mineru_record["original_source_name"]
        source_sha256 = mineru_record["source_sha256"]
    else:
        original_source = source_path
        original_source_name = source_path.name
        source_sha256 = ""

    audit_index = _load_pdf_audit_index(processed_dir / "pdf_audit_report.jsonl", source_dir)
    audit_record = _find_audit_record(
        audit_index=audit_index,
        original_source=original_source,
        source_dir=source_dir,
        source_sha256=source_sha256,
    )

    source_title = _clean_title(audit_record.get("metadata_title") if audit_record else "")
    if audit_record and not source_sha256:
        source_sha256 = str(audit_record.get("sha256") or "")

    display_name = source_title or original_source_name or source_path.name
    return {
        "source_name": display_name,
        "display_name": display_name,
        "source_title": source_title,
        "original_source_name": original_source_name,
        "original_source": str(original_source),
        "source_sha256": source_sha256,
    }
