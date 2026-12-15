"""Append thesis measurements without changing the existing eight-column ledger."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Mapping
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

LEDGER_FIELDS = (
    "metric", "value", "unit", "source_command", "source_file", "date", "used_in", "status",
)


def append_numbers(
    path: Path,
    numbers: Iterable[Mapping[str, object]],
    *,
    source_command: str,
    source_file: str,
    used_in: str,
    status: str = "measured",
    date: str | None = None,
) -> None:
    """Validate before appending; preserve all existing bytes, including a UTF-8 BOM.

    A malformed/old four-column ledger is rejected instead of silently adding rows with
    different meanings. A final missing newline is added before the first new row.
    """
    entries = list(numbers)
    if not entries:
        return
    rows = []
    for number in entries:
        if not all(key in number for key in ("metric", "value", "unit")):
            raise ValueError("ledger measurements require metric, value, and unit")
        rows.append({
            "metric": number["metric"], "value": number["value"], "unit": number["unit"],
            "source_command": source_command, "source_file": source_file,
            "date": date or datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat(),
            "used_in": used_in, "status": status,
        })
    has_content = path.exists() and path.stat().st_size > 0
    if has_content:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            if tuple(next(reader, ())) != LEDGER_FIELDS:
                raise ValueError(f"incompatible thesis ledger header: {path}")
            for line, row in enumerate(reader, 2):
                if row and len(row) != len(LEDGER_FIELDS):
                    raise ValueError(f"malformed thesis ledger row {line}: {path}")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=LEDGER_FIELDS, lineterminator="\n")
    if not has_content:
        writer.writeheader()
    writer.writerows(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as handle:
        if has_content:
            with path.open("rb") as existing:
                existing.seek(-1, 2)
                if existing.read(1) not in (b"\n", b"\r"):
                    handle.write(b"\n")
        handle.write(output.getvalue().encode("utf-8"))
