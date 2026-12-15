"""Unit normalization and plausibility checks for extracted measurements (plan v2, R2)."""

from __future__ import annotations

from backend.infrastructure.ingestion.llm_extraction.schemas import CANONICAL_UNITS
from backend.infrastructure.ingestion.text_normalization import (
    normalize_scientific_text,
    unify_units,
)

# (property, unit as returned after unify_units) -> factor to the canonical unit
_CONVERSIONS: dict[tuple[str, str], float] = {
    ("specific_capacity", "Ah/g"): 1000.0,
    ("specific_capacity", "mAh/g"): 1.0,
    ("energy_density", "mWh/g"): 1.0,
    ("energy_density", "Wh/kg"): 1.0,
    ("diffusion_coefficient", "m2/s"): 1e4,
    ("diffusion_coefficient", "cm2/s"): 1.0,
    ("average_voltage", "mV"): 0.001,
    ("average_voltage", "V"): 1.0,
}

# Generous physical bounds; values outside are flagged "implausible", never silently fixed.
PLAUSIBLE_RANGES: dict[str, tuple[float, float]] = {
    "specific_capacity": (1.0, 500.0),
    "capacity_retention": (1.0, 110.0),
    "average_voltage": (0.5, 6.0),
    "initial_coulombic_efficiency": (10.0, 110.0),
    "energy_density": (10.0, 1500.0),
    "diffusion_coefficient": (1e-20, 1e-4),
}


def _clean_unit(unit: str) -> str:
    # Full normalization handles unicode minus signs and LaTeX ("g$^{-1}$") as well.
    unit = normalize_scientific_text(unit)
    return unit.replace("·", "").replace(" ", "")


def normalize_value(property_name: str, value: float, unit: str) -> tuple[float, str]:
    """Convert to the canonical unit when the conversion is known; otherwise keep as-is."""
    canonical = CANONICAL_UNITS[property_name]
    cleaned = _clean_unit(unit or canonical)
    if cleaned in {"", canonical}:
        return value, canonical
    factor = _CONVERSIONS.get((property_name, cleaned))
    if factor is None:
        return value, cleaned
    return value * factor, canonical


def normalize_current_density(value: float | None, raw: str | None) -> float | None:
    """The prompt asks for mA/g; convert when the raw condition clearly states A/g."""
    if value is None:
        return None
    text = unify_units(raw or "")
    if "A/g" in text and "mA/g" not in text and value < 50:
        return value * 1000.0
    return value


def plausibility(property_name: str, value: float, unit: str) -> str:
    low, high = PLAUSIBLE_RANGES[property_name]
    if unit != CANONICAL_UNITS[property_name] or not (low <= value <= high):
        return "implausible"
    return ""
