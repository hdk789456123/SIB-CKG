"""Repeat-run stability of structured extraction (plan v2, R2 / thesis §3 evaluation protocol).

LLM extraction is sampled, so the same chunk can yield slightly different records across
runs. Reporting how stable the output is closes an obvious reviewer question ("would your
numbers change if you re-ran it?") and separates genuine extraction failures from sampling
noise. Records are compared on an identity key that includes the conditions, because the same
capacity under a different voltage window is a different fact.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord


def _round(value: float | None) -> float | None:
    return None if value is None else round(float(value), 3)


def record_key(record: MeasurementRecord) -> tuple[object, ...]:
    """Identity of one extracted fact, tolerant to wording but not to conditions."""
    return (
        record.property,
        record.material_mention.strip().lower(),
        _round(record.value),
        (record.unit or "").strip().lower(),
        _round(record.c_rate),
        _round(record.current_density_mA_g),
        _round(record.voltage_low_V),
        _round(record.voltage_high_V),
        None if record.cycle_number is None else int(record.cycle_number),
    )


def jaccard(left: set[object], right: set[object]) -> float:
    """Overlap of two record sets; 0.0 when both are empty (no agreement to claim)."""
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


@dataclass
class StabilityReport:
    runs: int
    per_pair: list[float]
    mean_jaccard: float
    min_jaccard: float
    n_records_mean: float


def stability_from_runs(runs: list[list[MeasurementRecord]]) -> StabilityReport:
    """Pairwise agreement across repeated extractions of the same input."""
    if not runs:
        return StabilityReport(runs=0, per_pair=[], mean_jaccard=0.0, min_jaccard=0.0, n_records_mean=0.0)
    key_sets = [{record_key(record) for record in run} for run in runs]
    pairs = [jaccard(left, right) for left, right in combinations(key_sets, 2)]
    mean = sum(pairs) / len(pairs) if pairs else 1.0
    return StabilityReport(
        runs=len(runs),
        per_pair=pairs,
        mean_jaccard=mean,
        min_jaccard=min(pairs) if pairs else 1.0,
        n_records_mean=sum(len(run) for run in runs) / len(runs),
    )
