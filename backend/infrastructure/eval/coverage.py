"""Condition-space coverage analysis (plan v2, R3b / thesis chapter 4).

A performance database is only usable where its test conditions are actually covered:
"capacity at 1C" is unsupported if every record was measured at 0.1C. This module buckets
grounded measurement records on the three conditions that decide comparability — current
density, upper cut-off voltage and cycle number — and reports both the occupied cells and
the empty cells inside the observed bounding box, so that thin regions of the design space
are visible instead of hidden behind a single record count.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import product

import pandas as pd

from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord

# Half-open buckets; the last one is open-ended ("2000+").
CURRENT_EDGES: tuple[float, ...] = (0.0, 50.0, 150.0, 500.0, 2000.0)
C_RATE_EDGES: tuple[float, ...] = (0.0, 0.2, 1.0, 5.0, 10.0)
VOLTAGE_EDGES: tuple[float, ...] = (0.0, 4.0, 4.3, 4.6)
CYCLE_EDGES: tuple[float, ...] = (0.0, 1.0, 50.0, 200.0, 1000.0)

CURRENT_UNITS = {"mA/g": CURRENT_EDGES, "C": C_RATE_EDGES}


def bucket_label(value: float, edges: tuple[float, ...]) -> str:
    if not math.isfinite(value) or value < edges[0]:
        raise ValueError("bucket value must be finite and within the nonnegative condition domain")
    for low, high in zip(edges, edges[1:], strict=False):
        if low <= value < high:
            return f"{low:g}-{high:g}"
    return f"{edges[-1]:g}+"


def _all_labels(edges: tuple[float, ...]) -> list[str]:
    return [f"{low:g}-{high:g}" for low, high in zip(edges, edges[1:], strict=False)] + [f"{edges[-1]:g}+"]


@dataclass
class CoverageResult:
    cells: list[dict[str, object]]
    gaps: list[dict[str, object]]
    total: int
    incomplete: int

    @property
    def coverage_ratio(self) -> float:
        """Share of cells inside the observed bounding box that actually hold a record."""
        box = len(self.cells) + len(self.gaps)
        return len(self.cells) / box if box else 0.0

    def to_frame(self) -> pd.DataFrame:
        rows = [{**cell, "kind": "observed"} for cell in self.cells]
        rows += [{**gap, "kind": "gap"} for gap in self.gaps]
        return pd.DataFrame(rows, columns=["current_unit", "current_bucket", "voltage_bucket", "cycle_bucket", "count", "kind"])


def _current_of(record: MeasurementRecord) -> tuple[str, float] | None:
    # Density is preferred if both are recorded; no record is duplicated and no
    # material-independent reference capacity is invented to convert C to mA/g.
    if record.current_density_mA_g is not None:
        return "mA/g", float(record.current_density_mA_g)
    if record.c_rate is not None:
        return "C", float(record.c_rate)
    return None


def analyse_coverage(records: list[MeasurementRecord], *, property_name: str | None = None) -> CoverageResult:
    """Count records per (current, voltage, cycle) cell and list the empty cells around them."""
    counts: dict[tuple[str, str, str, str], int] = {}
    incomplete = 0
    total = 0
    for record in records:
        if property_name is not None and record.property != property_name:
            continue
        total += 1
        current, voltage, cycle = _current_of(record), record.voltage_high_V, record.cycle_number
        if current is None or voltage is None or cycle is None:
            incomplete += 1
            continue
        unit, current_value = current
        try:
            key = (
                unit, bucket_label(current_value, CURRENT_UNITS[unit]),
                bucket_label(float(voltage), VOLTAGE_EDGES),
                bucket_label(float(cycle), CYCLE_EDGES),
            )
        except ValueError:
            incomplete += 1
            continue
        counts[key] = counts.get(key, 0) + 1

    order = {
        "current": {unit: {label: index for index, label in enumerate(_all_labels(edges))}
                    for unit, edges in CURRENT_UNITS.items()},
        "voltage": {label: index for index, label in enumerate(_all_labels(VOLTAGE_EDGES))},
        "cycle": {label: index for index, label in enumerate(_all_labels(CYCLE_EDGES))},
    }

    def _row(key: tuple[str, str, str, str], count: int) -> dict[str, object]:
        return {"current_unit": key[0], "current_bucket": key[1], "voltage_bucket": key[2],
                "cycle_bucket": key[3], "count": count}

    cells = [_row(key, count) for key, count in sorted(counts.items(), key=lambda item: (
        item[0][0], order["current"][item[0][0]][item[0][1]],
        order["voltage"][item[0][2]], order["cycle"][item[0][3]]
    ))]

    gaps = []
    for unit, current_edges in CURRENT_UNITS.items():
        unit_keys = [key[1:] for key in counts if key[0] == unit]
        observed_by_dim = []
        for axis, edges in enumerate((current_edges, VOLTAGE_EDGES, CYCLE_EDGES)):
            labels = _all_labels(edges)
            positions = [index for index, label in enumerate(labels) if any(key[axis] == label for key in unit_keys)]
            observed_by_dim.append(labels[min(positions):max(positions) + 1] if positions else [])
        gaps.extend(_row((unit, *combo), 0) for combo in product(*observed_by_dim)
                    if (unit, *combo) not in counts)
    gaps.sort(key=lambda row: (
        str(row["current_unit"]), order["current"][str(row["current_unit"])][str(row["current_bucket"])],
        order["voltage"][str(row["voltage_bucket"])],
        order["cycle"][str(row["cycle_bucket"])],
    ))
    return CoverageResult(cells=cells, gaps=gaps, total=total, incomplete=incomplete)
