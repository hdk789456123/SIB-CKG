"""Feature construction: composition fractions, structure, family, dopants, test conditions."""

from __future__ import annotations

import math
from collections.abc import Iterable

from backend.infrastructure.graph.entity_resolution import family_from_composition
from backend.infrastructure.graph.formula import parse_formula
from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord

FAMILIES = ("layered_oxide", "polyanion", "pba", "other_oxide", "other")
STRUCTURES = ("P2", "O3", "P3", "NASICON", "tunnel")
CONDITION_COLUMNS = ("log_current_density", "c_rate", "voltage_low_V", "voltage_high_V", "log_cycle_number", "temperature_C")


def _log(value: float | None) -> float:
    return math.log10(value) if value and value > 0 else math.nan


def structure_flags(text: str | None) -> dict[str, float]:
    upper = (text or "").upper()
    return {f"struct_{name}": float(name.upper() in upper) for name in STRUCTURES}


def featurize(
    record: MeasurementRecord,
    *,
    structure_type: str | None = None,
    dopants: Iterable[str] = (),
    elements: Iterable[str] | None = None,
) -> dict[str, float] | None:
    """Return a feature dict, or None when the material has no parseable composition."""
    parsed = parse_formula(record.formula or record.material_mention or "")
    if parsed is None:
        return None
    total = sum(parsed.composition.values()) or 1.0
    features: dict[str, float] = {}
    for symbol in elements if elements is not None else parsed.composition:
        features[f"el_{symbol}"] = parsed.composition.get(symbol, 0.0) / total
    family = family_from_composition(parsed.composition)
    for name in FAMILIES:
        features[f"family_{name}"] = float(family == name)
    features.update(structure_flags(structure_type))
    dopant_set = {d for d in dopants}
    features["n_dopants"] = float(len(dopant_set))
    features["has_composite"] = float(bool(parsed.composite))
    features["log_current_density"] = _log(record.current_density_mA_g)
    features["c_rate"] = record.c_rate if record.c_rate is not None else math.nan
    features["voltage_low_V"] = record.voltage_low_V if record.voltage_low_V is not None else math.nan
    features["voltage_high_V"] = record.voltage_high_V if record.voltage_high_V is not None else math.nan
    features["log_cycle_number"] = _log(record.cycle_number)
    features["temperature_C"] = record.temperature_C if record.temperature_C is not None else math.nan
    return features
