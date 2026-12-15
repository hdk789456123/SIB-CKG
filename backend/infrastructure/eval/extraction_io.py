"""Load gold / predicted measurement records and adapt the legacy regex output (plan v2, R0)."""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Iterable
from pathlib import Path

from pydantic import ValidationError

from backend.infrastructure.graph.formula import parse_formula
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    MaterialRecord,
    MeasurementRecord,
)

PAPER_ID_PATTERN = re.compile(r"(?:^|[/_\\])(P\d{3,4})_")
VOLTAGE_WINDOW_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*V")

GOLD_PAPERS_FILE = "papers.csv"
GOLD_MEASUREMENTS_FILE = "measurements.csv"
GOLD_MATERIALS_FILE = "materials.csv"


def paper_id_from_path(path: str) -> str | None:
    match = PAPER_ID_PATTERN.search(path or "")
    return match.group(1) if match else None


def _read_rows(path: Path) -> Iterable[dict[str, object]]:
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            yield from csv.DictReader(handle)
        return
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def load_measurements(path: Path, *, strict: bool = True) -> list[MeasurementRecord]:
    """Load CSV (gold, edited in Excel/WPS) or JSONL (predictions).

    Rows with a blank ``property`` are skipped (lets annotators keep spacer rows). Invalid
    rows raise with their line number when ``strict`` so annotation errors surface early.
    """
    records: list[MeasurementRecord] = []
    for line_number, row in enumerate(_read_rows(path), start=2):
        if not str(row.get("property") or "").strip():
            continue
        try:
            records.append(MeasurementRecord.model_validate(row))
        except ValidationError as error:
            if strict:
                raise ValueError(f"{path}:{line_number}: invalid measurement row: {error}") from error
    return records


def load_materials(path: Path) -> list[MaterialRecord]:
    return [
        MaterialRecord.model_validate(row)
        for row in _read_rows(path)
        if str(row.get("mention") or "").strip()
    ]


def load_gold_paper_ids(gold_dir: Path, split: str = "all") -> list[str]:
    papers_path = gold_dir / GOLD_PAPERS_FILE
    with papers_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return [
        str(row["paper_id"])
        for row in rows
        if split == "all" or str(row.get("split", "")).strip() == split
    ]


def load_gold_measurements(gold_dir: Path, split: str = "all") -> list[MeasurementRecord]:
    paper_ids = set(load_gold_paper_ids(gold_dir, split))
    records = load_measurements(gold_dir / GOLD_MEASUREMENTS_FILE)
    return [record for record in records if record.paper_id in paper_ids]


def restrict_to_papers(
    records: list[MeasurementRecord], paper_ids: Iterable[str]
) -> list[MeasurementRecord]:
    allowed = set(paper_ids)
    return [record for record in records if record.paper_id in allowed]


def write_measurements_jsonl(records: Iterable[MeasurementRecord], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(record.model_dump_json(exclude_none=False) + "\n")
            count += 1
    return count


# ── Legacy regex baseline adapter ──────────────────────────────────────────────


def _first_parseable_formula(formulas: object) -> str | None:
    if not isinstance(formulas, list):
        return None
    for candidate in formulas:
        if isinstance(candidate, str) and parse_formula(candidate) is not None:
            return candidate
    return None


def _voltage_bounds(window: object) -> tuple[float | None, float | None]:
    if not isinstance(window, str):
        return None, None
    match = VOLTAGE_WINDOW_PATTERN.search(window)
    if not match:
        return None, None
    return float(match.group(1)), float(match.group(2))


def regex_baseline_records(extraction_rows: Iterable[dict[str, object]]) -> list[MeasurementRecord]:
    """Convert legacy ``extraction_preview.jsonl`` rows into measurement records.

    The legacy extractor reports at most one capacity and one retention per chunk and has
    no notion of which condition belongs to which number; we attach the chunk-level
    C-rate / cycle count / voltage window as its best guess. Exact duplicates are dropped.
    """
    seen: set[tuple[object, ...]] = set()
    records: list[MeasurementRecord] = []
    for row in extraction_rows:
        paper_id = paper_id_from_path(str(row.get("source") or ""))
        if paper_id is None:
            continue
        formula = _first_parseable_formula(row.get("formulas"))
        low, high = _voltage_bounds(row.get("voltage_window"))
        c_rate = row.get("max_c_rate")
        cycles = row.get("max_cycle_count")
        temperature = row.get("temperature_c")
        evidence = str(row.get("evidence_text") or "")[:500]
        modality = "table" if str(row.get("evidence_modality") or "") == "table" else "text"

        candidates: list[tuple[str, object, dict[str, object]]] = [
            (
                "specific_capacity",
                row.get("max_capacity_mAh_g"),
                {"c_rate": c_rate, "voltage_low_V": low, "voltage_high_V": high},
            ),
            ("capacity_retention", row.get("best_retention_pct"), {"cycle_number": cycles, "c_rate": c_rate}),
        ]
        for property_name, value, conditions in candidates:
            if not isinstance(value, (int, float)):
                continue
            key = (paper_id, property_name, float(value), formula, tuple(sorted(conditions.items())))
            if key in seen:
                continue
            seen.add(key)
            records.append(
                MeasurementRecord(
                    paper_id=paper_id,
                    material_mention=formula or "",
                    formula=formula,
                    property=property_name,  # type: ignore[arg-type]
                    value=float(value),
                    temperature_C=temperature if isinstance(temperature, (int, float)) else None,
                    modality=modality,  # type: ignore[arg-type]
                    evidence_quote=evidence,
                    source="regex",
                    **conditions,  # type: ignore[arg-type]
                )
            )
    return records
