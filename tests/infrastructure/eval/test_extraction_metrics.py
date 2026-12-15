from __future__ import annotations

from backend.infrastructure.eval.extraction_io import (
    load_gold_measurements,
    load_measurements,
    paper_id_from_path,
    regex_baseline_records,
)
from backend.infrastructure.eval.matching import match_records, materials_match
from backend.infrastructure.eval.metrics import (
    bootstrap_f1,
    condition_accuracy,
    dedupe_predictions,
    evaluate_measurements,
    per_property,
    prf_from_match,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord


def _m(**kwargs: object) -> MeasurementRecord:
    defaults: dict[str, object] = {
        "paper_id": "P001",
        "material_mention": "NMCP",
        "formula": "Na4MnCr(PO4)3",
        "property": "specific_capacity",
        "value": 130.0,
    }
    defaults.update(kwargs)
    return MeasurementRecord.model_validate(defaults)


# ── matching ──────────────────────────────────────────────────────────────────


def test_exact_match_is_true_positive() -> None:
    result = match_records([_m()], [_m()])
    assert len(result.pairs) == 1
    assert not result.unmatched_gold and not result.unmatched_pred


def test_value_within_one_percent_matches_but_not_beyond() -> None:
    assert len(match_records([_m(value=130.0)], [_m(value=131.0)]).pairs) == 1
    assert len(match_records([_m(value=130.0)], [_m(value=132.0)]).pairs) == 0


def test_fraction_and_decimal_formulas_match_in_strict_mode() -> None:
    gold = _m(material_mention="NNMO", formula="Na2/3Ni1/3Mn2/3O2")
    pred = _m(material_mention="Na0.67Ni0.33Mn0.67O2", formula=None)
    assert materials_match(gold, pred)


def test_wrong_material_fails_strict_but_passes_relaxed() -> None:
    gold = [_m(material_mention="pristine", formula="NaNi0.5Mn0.5O2")]
    pred = [_m(material_mention="Ti-doped", formula="NaNi0.5Mn0.48Ti0.02O2")]
    assert not match_records(gold, pred, mode="strict").pairs
    assert match_records(gold, pred, mode="relaxed").pairs


def test_gold_without_material_is_material_agnostic() -> None:
    assert match_records([_m(material_mention="", formula=None)], [_m()]).pairs


def test_full_cell_pipe_variants_match_in_strict_mode() -> None:
    gold = _m(material_mention="NVP/NSC-75||HC full cell", formula=None)
    for variant in ("NVP/NSC-75‖HC", "NVP/NSC-75∥HC", "NVP/NSC-75|HC"):
        pred = _m(material_mention=variant, formula=None)
        assert materials_match(gold, pred), variant
    # A genuinely different second component must still fail.
    assert not materials_match(gold, _m(material_mention="NVP/NSC-75‖Na", formula=None))


def test_property_and_paper_must_agree() -> None:
    assert not match_records([_m()], [_m(property="capacity_retention")]).pairs
    assert not match_records([_m()], [_m(paper_id="P002")]).pairs


def test_matching_is_one_to_one_and_prefers_closest_value() -> None:
    gold = [_m(value=130.0)]
    pred = [_m(value=130.9), _m(value=130.0)]
    result = match_records(gold, pred)
    assert len(result.pairs) == 1
    assert result.pairs[0].pred.value == 130.0
    assert len(result.unmatched_pred) == 1


def test_condition_agreement_breaks_ties() -> None:
    gold = [_m(c_rate=0.1), _m(c_rate=5.0)]
    pred = [_m(c_rate=5.0), _m(c_rate=0.1)]
    result = match_records(gold, pred)
    assert all(pair.gold.c_rate == pair.pred.c_rate for pair in result.pairs)


# ── metrics ───────────────────────────────────────────────────────────────────


def test_prf_counts() -> None:
    gold = [_m(value=130.0), _m(value=90.0, cycle_number=20)]
    pred = [_m(value=130.0), _m(value=55.0)]
    prf = prf_from_match(match_records(gold, pred))
    assert (prf.tp, prf.fp, prf.fn) == (1, 1, 1)
    assert prf.precision == 0.5 and prf.recall == 0.5 and prf.f1 == 0.5


def test_per_property_breakdown() -> None:
    gold = [_m(), _m(property="capacity_retention", value=88.0, cycle_number=20)]
    pred = [_m()]
    scores = per_property(match_records(gold, pred))
    assert scores["specific_capacity"].f1 == 1.0
    assert scores["capacity_retention"].recall == 0.0


def test_condition_accuracy_scores_matched_pairs_only() -> None:
    gold = [_m(c_rate=0.05, voltage_low_V=1.5, voltage_high_V=4.5, cycle_number=1)]
    pred = [_m(c_rate=0.05, voltage_low_V=1.5, voltage_high_V=4.3, cycle_number=1)]
    summary = condition_accuracy(match_records(gold, pred))
    assert summary["matched_pairs"] == 1
    assert summary["c_rate_accuracy"] == 1.0
    assert summary["voltage_high_V_accuracy"] == 0.0
    assert summary["all_conditions_correct"] == 0.0
    assert summary["cycle_number_stated"] == 1


def test_bootstrap_ci_brackets_point_estimate() -> None:
    gold = [_m(paper_id=f"P{i:03d}", value=100.0 + i) for i in range(10)]
    pred = [_m(paper_id=f"P{i:03d}", value=100.0 + i) for i in range(7)]
    interval = bootstrap_f1(gold, pred, iterations=200, seed=1)
    point = prf_from_match(match_records(gold, pred)).f1
    assert interval["f1_ci_low"] <= point <= interval["f1_ci_high"]


def test_evaluate_measurements_report_shape() -> None:
    report = evaluate_measurements([_m()], [_m()], bootstrap_iterations=50)
    assert report["strict"]["micro"]["f1"] == 1.0  # type: ignore[index]
    assert "bootstrap_95ci" in report["relaxed"]  # type: ignore[operator]


# ── io and regex baseline ─────────────────────────────────────────────────────


def test_paper_id_from_mineru_path() -> None:
    path = "/x/data/processed/mineru/P061_unknown_2021_high_energy-abc/full.md"
    assert paper_id_from_path(path) == "P061"
    assert paper_id_from_path("/x/other/full.md") is None


def test_regex_baseline_adapter_converts_and_dedupes() -> None:
    row = {
        "source": "/x/mineru/P005_abc/full.md",
        "formulas": ["Na", "NaNi0.5Mn0.5O2"],
        "max_capacity_mAh_g": 101.0,
        "max_c_rate": 5.0,
        "best_retention_pct": 90.0,
        "max_cycle_count": 100,
        "voltage_window": "2.0-4.2 V",
        "evidence_text": "…",
        "evidence_modality": "text",
    }
    records = regex_baseline_records([row, dict(row)])
    assert len(records) == 2
    capacity = next(r for r in records if r.property == "specific_capacity")
    assert capacity.formula == "NaNi0.5Mn0.5O2"
    assert (capacity.c_rate, capacity.voltage_low_V, capacity.voltage_high_V) == (5.0, 2.0, 4.2)
    retention = next(r for r in records if r.property == "capacity_retention")
    assert retention.cycle_number == 100


def test_gold_csv_round_trip_with_bom_blank_cells_and_split(tmp_path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "papers.csv").write_text(
        "paper_id,split\nP001,dev\nP002,test\n", encoding="utf-8"
    )
    (tmp_path / "measurements.csv").write_text(
        "﻿paper_id,material_mention,formula,property,value,unit,c_rate,cycle_number,modality,annotator\n"
        "P001,NMCP,Na4MnCr(PO4)3,specific_capacity,130,mAh/g,0.05,1,text,hdk\n"
        "P002,NMCP,,capacity_retention,88,%,,20,text,hdk\n"
        ",,,,,,,,,\n",
        encoding="utf-8",
    )
    test_gold = load_gold_measurements(tmp_path, "test")
    assert len(test_gold) == 1
    assert test_gold[0].formula is None and test_gold[0].cycle_number == 20
    assert len(load_measurements(tmp_path / "measurements.csv")) == 2


# ── projections: dedup / combined mentions / per family ──────────────────────


def test_dedupe_predictions_folds_repeats_but_keeps_distinct_samples() -> None:
    repeated = [_m(), _m(), _m()]
    two_samples = repeated + [_m(material_mention="NFM", formula="NaNi1/3Fe1/3Mn1/3O2")]
    kept = dedupe_predictions(two_samples)
    # Three extractions of one fact collapse to one; the second sample keeps its own row.
    assert len(kept) == 2
    assert {record.material_mention for record in kept} == {"NMCP", "NFM"}


def test_dedupe_predictions_keeps_different_conditions_and_cycles() -> None:
    records = [_m(cycle_number=1), _m(cycle_number=500), _m(c_rate=1.0)]
    assert len(dedupe_predictions(records)) == 3


def test_combined_mentions_are_reported_separately_not_in_micro() -> None:
    gold = [_m(), _m(material_mention="gamma=0.25 and 0.5", formula=None)]
    pred = [_m()]  # the model only found the single-sample row
    report = evaluate_measurements(gold, pred, bootstrap_iterations=20)
    assert report["strict"]["micro"]["f1"] == 1.0  # type: ignore[index]
    assert report["combined"]["gold_total"] == 1  # type: ignore[index]
    assert report["combined"]["matched"] == 0  # type: ignore[index]


def test_combined_rows_can_be_included_when_asked() -> None:
    gold = [_m(), _m(material_mention="gamma=0.25 and 0.5", formula=None)]
    report = evaluate_measurements(gold, [_m()], bootstrap_iterations=20, exclude_combined=False)
    assert report["strict"]["micro"]["tp"] == 1  # type: ignore[index]
    assert report["strict"]["micro"]["fn"] == 1  # type: ignore[index]
    assert report["combined"]["excluded"] is False  # type: ignore[index]


def test_per_family_breakdown_uses_paper_mapping() -> None:
    gold = [_m(paper_id="P001"), _m(paper_id="P002", material_mention="NVP", formula="Na3V2(PO4)3")]
    pred = [_m(paper_id="P001")]
    report = evaluate_measurements(
        gold, pred, bootstrap_iterations=20,
        paper_family={"P001": "layered_oxide", "P002": "polyanion"},
    )
    families = report["strict"]["per_family"]  # type: ignore[index]
    assert families["layered_oxide"]["f1"] == 1.0
    assert families["polyanion"]["recall"] == 0.0


def test_dedup_projection_is_reported_next_to_raw() -> None:
    gold = [_m()]
    pred = [_m(), _m(), _m()]
    report = evaluate_measurements(gold, pred, bootstrap_iterations=20)
    assert report["strict"]["micro"]["fp"] == 2  # type: ignore[index]
    assert report["dedup"]["strict"]["micro"]["fp"] == 0  # type: ignore[index]
    assert report["dedup"]["n_pred"] == 1  # type: ignore[index]


