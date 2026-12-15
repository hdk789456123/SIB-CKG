from __future__ import annotations

from backend.infrastructure.eval.coverage import analyse_coverage
from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord


def _rec(paper: str, **kw: object) -> MeasurementRecord:
    return MeasurementRecord.model_validate(
        {"paper_id": paper, "material_mention": "m", "property": "specific_capacity", "value": 100.0, "unit": "mAh/g", **kw}
    )


def test_counts_and_incomplete_records() -> None:
    records = [
        _rec("P1", current_density_mA_g=100, voltage_high_V=4.3, cycle_number=1),
        _rec("P2", current_density_mA_g=120, voltage_high_V=4.3, cycle_number=50),
        _rec("P3", current_density_mA_g=3000, voltage_high_V=4.7, cycle_number=500),
        _rec("P4"),
        _rec("P5", c_rate=0.5, voltage_high_V=4.0, cycle_number=100),
    ]
    result = analyse_coverage(records)
    assert result.total == 5
    assert result.incomplete == 1
    assert sum(cell["count"] for cell in result.cells) == 4
    assert {"current_bucket", "voltage_bucket", "cycle_bucket", "count"} <= set(result.cells[0])


def test_c_rate_is_used_when_current_density_is_missing() -> None:
    result = analyse_coverage([_rec("P1", c_rate=0.5, voltage_high_V=4.0, cycle_number=1)])
    assert result.incomplete == 0
    assert result.cells[0]["current_unit"] == "C"
    assert result.cells[0]["current_bucket"] == "0.2-1"


def test_c_rate_and_mass_current_never_share_a_cell_or_gap_box() -> None:
    records = [
        _rec("P1", c_rate=0.5, voltage_high_V=4.0, cycle_number=1),
        _rec("P2", current_density_mA_g=85, voltage_high_V=4.5, cycle_number=100),
    ]
    result = analyse_coverage(records)
    assert len(result.cells) == 2
    assert {row["current_unit"] for row in result.cells} == {"C", "mA/g"}
    assert result.gaps == []  # Each unit has one independently observed cell.
    assert result.coverage_ratio == 1.0


def test_invalid_nonfinite_or_negative_conditions_are_incomplete() -> None:
    result = analyse_coverage([
        _rec("P1", c_rate=float("nan"), voltage_high_V=4.0, cycle_number=1),
        _rec("P2", current_density_mA_g=-1, voltage_high_V=4.0, cycle_number=1),
        _rec("P3", c_rate=1, voltage_high_V=float("inf"), cycle_number=1),
        _rec("P4", c_rate=1, voltage_high_V=4.0, cycle_number=-1),
    ])
    assert result.incomplete == result.total == 4
    assert result.cells == result.gaps == []


def test_gaps_do_not_overlap_observed_cells() -> None:
    records = [
        _rec("P1", current_density_mA_g=10, voltage_high_V=3.9, cycle_number=1),
        _rec("P2", current_density_mA_g=100, voltage_high_V=4.4, cycle_number=100),
    ]
    result = analyse_coverage(records)
    observed = {(c["current_bucket"], c["voltage_bucket"], c["cycle_bucket"]) for c in result.cells}
    gaps = {(g["current_bucket"], g["voltage_bucket"], g["cycle_bucket"]) for g in result.gaps}
    assert gaps, "two distant points must leave untested cells inside their bounding box"
    assert not observed & gaps
    assert all(g["count"] == 0 for g in result.gaps)


def test_observed_bounding_box_keeps_unobserved_intermediate_buckets() -> None:
    result = analyse_coverage([
        _rec("P1", current_density_mA_g=10, voltage_high_V=4.0, cycle_number=1),
        _rec("P2", current_density_mA_g=600, voltage_high_V=4.0, cycle_number=1),
    ])
    assert {row["current_bucket"] for row in result.gaps} == {"50-150", "150-500"}
    assert result.coverage_ratio == 0.5


def test_frame_shape_matches_cells() -> None:
    result = analyse_coverage([_rec("P1", current_density_mA_g=100, voltage_high_V=4.3, cycle_number=10)])
    frame = result.to_frame()
    assert len(frame) == len(result.cells) + len(result.gaps)
    assert set(frame.columns) == {"current_unit", "current_bucket", "voltage_bucket", "cycle_bucket", "count", "kind"}
