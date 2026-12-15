from __future__ import annotations

import csv
import importlib.util
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def validator():
    spec = importlib.util.spec_from_file_location(
        "validate_gold_drafts", PROJECT_ROOT / "scripts/validate_gold_drafts.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _row(**changes: str) -> dict[str, str]:
    return {
        "paper_id": "PTEST",
        "material_mention": "NVP",
        "property": "specific_capacity",
        "value": "100",
        "unit": "mAh/g",
        "voltage_low_V": "2.75",
        "voltage_high_V": "4.2",
        "evidence_quote": "NVP delivers 100 mAh/g.",
        **changes,
    }


def test_rejects_reversed_numeric_voltage_bounds(validator) -> None:
    row = _row(voltage_low_V="4.2", voltage_high_V="2.75")
    assert any("上下限倒置" in p for p in validator.check_row(row, row["evidence_quote"]))


@pytest.mark.parametrize("field", ["value", "voltage_low_V", "voltage_high_V", "c_rate"])
@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_rejects_nonfinite_numbers(validator, field: str, value: str) -> None:
    row = _row(**{field: value})
    assert any("非有限数值" in p for p in validator.check_row(row, row["evidence_quote"]))


@pytest.mark.parametrize("low,high", [("2.75", "4.2"), ("", "4.2"), ("2.75", ""), ("", "")])
def test_allows_ordered_or_unreported_voltage_bounds(validator, low: str, high: str) -> None:
    row = _row(voltage_low_V=low, voltage_high_V=high)
    assert validator.check_row(row, row["evidence_quote"]) == []


def test_reported_ice_above_100_percent_remains_valid(validator) -> None:
    row = _row(property="initial_coulombic_efficiency", value="204", unit="%")
    assert validator.check_row(row, row["evidence_quote"]) == []


def test_signed_corrections_are_present_in_drafts_and_frozen_gold() -> None:
    """Check historical signoffs against their frozen 572-row snapshot.

    Later R0 versions may explicitly split or exclude these records and replace
    their notes. Those authorized revisions do not invalidate the original
    signoff regression; current-version integrity is checked by its own verifier.
    """
    gold = PROJECT_ROOT / "data/gold"

    def read(path: Path) -> list[dict[str, str]]:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    merged = read(gold / "versions/ai-assisted-20261215-working-v1/base_snapshot/measurements.csv")
    assert len(merged) == 572
    expected = {
        ("P0162", 2): {"cycle_number": ""},
        ("P0162", 3): {"cycle_number": ""},
        ("P0162", 4): {"cycle_number": ""},
        ("P0162", 5): {"cycle_number": ""},
        ("P0162", 7): {"material_mention": "Com-NaNMFT"},
        ("P083", 16): {"c_rate": "0.1"},
    }
    for (paper_id, row_number), changes in expected.items():
        draft = read(gold / "drafts" / f"{paper_id}_draft.csv")[row_number - 1]
        assert all(draft[field] == value for field, value in changes.items())
        assert draft in merged
    p058 = read(gold / "drafts/P058_draft.csv")
    reported = [row for row in p058 if row["voltage_low_V"] and row["voltage_high_V"]]
    assert len(reported) == 22
    assert all(float(row["voltage_low_V"]) < float(row["voltage_high_V"]) for row in reported)
    assert all(row in merged for row in p058)
