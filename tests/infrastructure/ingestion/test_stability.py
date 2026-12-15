from __future__ import annotations

from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord
from backend.infrastructure.ingestion.llm_extraction.stability import (
    jaccard,
    record_key,
    stability_from_runs,
)


def _rec(mention: str, value: float, **kw: object) -> MeasurementRecord:
    return MeasurementRecord.model_validate(
        {"paper_id": "P1", "material_mention": mention, "property": "specific_capacity", "value": value, "unit": "mAh/g", **kw}
    )


def test_record_key_ignores_condition_order_but_keeps_conditions() -> None:
    a = _rec("NVP", 110.0, c_rate=1.0, cycle_number=10)
    b = _rec("nvp", 110.0, c_rate=1.0, cycle_number=10)
    c = _rec("NVP", 110.0, c_rate=1.0, cycle_number=20)
    assert record_key(a) == record_key(b)
    assert record_key(a) != record_key(c)


def test_jaccard_bounds() -> None:
    assert jaccard(set(), set()) == 0.0
    assert jaccard({"a"}, set()) == 0.0
    assert jaccard({"a", "b"}, {"a", "b"}) == 1.0
    assert abs(jaccard({"a", "b"}, {"b", "c"}) - 1 / 3) < 1e-9


def test_identical_runs_are_perfectly_stable() -> None:
    run = [_rec("NVP", 110.0), _rec("NVP", 105.0, c_rate=2.0)]
    report = stability_from_runs([run, list(run), list(run)])
    assert report.runs == 3
    assert report.mean_jaccard == 1.0
    assert report.min_jaccard == 1.0
    assert len(report.per_pair) == 3
    assert report.n_records_mean == 2.0


def test_disjoint_runs_score_zero() -> None:
    report = stability_from_runs([[_rec("NVP", 110.0)], [_rec("NVP", 999.0)]])
    assert report.mean_jaccard == 0.0


def test_single_run_is_degenerate_but_reported() -> None:
    report = stability_from_runs([[_rec("NVP", 110.0)]])
    assert report.runs == 1
    assert report.per_pair == []
    assert report.mean_jaccard == 1.0
