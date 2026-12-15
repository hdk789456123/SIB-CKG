"""Offline numeric-record candidate and freeze boundaries; all data are synthetic."""

from __future__ import annotations

import csv
import json
from copy import deepcopy
from pathlib import Path

import pytest

from backend.infrastructure.eval.qa_runner import (
    SystemAnswer,
    load_benchmark,
    run_benchmark,
    save_results,
    summarize,
)
from scripts import make_benchmark_v2 as script

PAPERS = {"P101": {"split": "dev"}, "P102": {"split": "test"}}
SOURCE = {
    "paper_id": "P101", "material_mention": " Sample-A  2 ", "formula": "Na3V2(PO4)3",
    "property": "specific_capacity", "value": "120.123456789", "unit": "mAh/g",
    "c_rate": "0.123456789", "current_density_mA_g": "150", "cycle_number": "100",
    "voltage_high_V": "4.25", "temperature_C": "0",
}


def candidates(source: list[dict] | None = None) -> list[dict]:
    rows = script._numeric_record_questions(source or [SOURCE], PAPERS, 60)
    script._assign_ids(rows)
    return rows


def write_candidates(out: Path, rows: list[dict]) -> None:
    out.mkdir(exist_ok=True)
    with (out / "candidates.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=script.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def test_question_and_reference_preserve_sample_and_every_explicit_condition() -> None:
    [row] = candidates()
    record = json.loads(row["expected_record"])
    assert record["material"] == "Sample-A 2"
    assert "Na3V2(PO4)3" not in row["question"]
    assert record["conditions"] == {"c_rate": 0.123456789, "current_density_mA_g": 150,
                                    "cycle_number": 100, "voltage_high_V": 4.25, "temperature_C": 0}
    for text in ("Sample-A 2", "0.123456789C", "150 mA/g", "100 cycles", "upper voltage limit of 4.25 V", "0 °C"):
        assert text in row["question"]
    assert "120.123456789" not in row["question"]
    assert "P101" not in row["question"]
    assert not row.get("verified")


@pytest.mark.parametrize("changes", [
    {"cycle_number": "100.5"}, {"c_rate": "NaN"}, {"temperature_C": "inf"},
    {"voltage_low_V": "4.5", "voltage_high_V": "4.0"}, {"material_mention": ""},
    {"value": "inf"}, {"current_density_mA_g": "-1"},
    {"c_rate": "", "current_density_mA_g": "", "cycle_number": "", "voltage_high_V": "", "temperature_C": ""},
])
def test_generation_skips_invalid_records_instead_of_coercing_them(changes: dict) -> None:
    assert script._numeric_record_questions([{**SOURCE, **changes}], PAPERS, 60) == []


def test_case_and_sample_punctuation_are_preserved_and_ambiguous_questions_are_dropped() -> None:
    rows = candidates([SOURCE, {**SOURCE, "material_mention": "sample-a 2"},
                       {**SOURCE, "material_mention": "SampleA 2"}])
    assert {json.loads(row["expected_record"])["material"] for row in rows} == {
        "Sample-A 2", "sample-a 2", "SampleA 2",
    }
    for conflict in ({"value": "119"}, {"paper_id": "P102"}):
        assert script._numeric_record_questions([SOURCE, {**SOURCE, **conflict}], PAPERS, 60) == []
    assert len(candidates([SOURCE, SOURCE])) == 1


def test_opt_in_generation_requires_new_explicit_output_directory(tmp_path: Path) -> None:
    for args in (["--numeric-record"],
                 ["--numeric-record", "--out-dir", str(script.OUT_DIR)],
                 ["--numeric-record", "--out-dir", str(script.OUT_DIR / "nested")],
                 ["--numeric-record", "--freeze", "--out-dir", str(tmp_path / "new")]):
        with pytest.raises(SystemExit):
            script.main(args)
    marker = tmp_path / "existing.txt"
    marker.write_text("keep")
    with pytest.raises(SystemExit):
        script.main(["--numeric-record", "--out-dir", str(tmp_path)])
    assert marker.read_text() == "keep"


def test_opt_in_generation_keeps_review_gate_and_leaves_legacy_generation_as_default(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(script, "_load_papers", lambda: PAPERS)
    monkeypatch.setattr(script, "_load_measurements", lambda: [SOURCE])
    for name in ("_rate_delta_questions", "_family_ranking_questions", "_multihop_questions"):
        monkeypatch.setattr(script, name, lambda *_: [])
    out = tmp_path / "new-candidates"
    assert script.main(["--numeric-record", "--out-dir", str(out), "--d-limit", "0"]) == 0
    with (out / "candidates.csv").open() as handle:
        [row] = list(csv.DictReader(handle))
    assert row["answer_format"] == "numeric_record" and row["verified"] == ""
    assert script._freeze(out) == 1
    assert not (out / "dev.jsonl").exists()
    [legacy] = script._numeric_questions([SOURCE], PAPERS, 1)
    assert "answer_format" not in legacy and "expected_record" not in legacy


@pytest.mark.parametrize("payload", [
    '{"material":"A","material":"B"}',
    '{"value":NaN}',
    '{"value":Infinity}',
    '{"material":"A","property":"specific_capacity","value":1,"unit":"mAh/g","conditions":{"c_rate":1,"c_rate":2}}',
    'not JSON',
])
def test_csv_contract_rejects_ambiguous_json_reference(payload: str) -> None:
    [row] = candidates()
    row["expected_record"] = payload
    with pytest.raises(ValueError, match="expected_record"):
        script._to_item(row, row["split"])


@pytest.mark.parametrize("changes", [
    {"expected_record": ""}, {"answer_format": ""}, {"expected_value": "121"},
    {"expected_unit": "V"}, {"tolerance": "nan"}, {"category": "aggregate"},
    {"expected_value": "", "expected_unit": "V"},
])
def test_csv_contract_rejects_missing_or_conflicting_reference(changes: dict) -> None:
    [row] = candidates()
    row.update(changes)
    with pytest.raises(ValueError, match="expected_record"):
        script._to_item(row, row["split"])


def test_all_rows_are_validated_before_either_frozen_split_is_written(tmp_path: Path) -> None:
    [dev] = candidates()
    dev["verified"] = "1"  # synthetic fixture, never marks real data reviewed
    bad = {**deepcopy(dev), "benchmark_id": "A002", "split": "test", "expected_record": "{}"}
    out = tmp_path / "freeze"
    write_candidates(out, [dev, bad])
    for name in ("dev.jsonl", "test.jsonl"):
        (out / name).write_text("previous frozen fixture")
    with pytest.raises(ValueError, match="expected_record"):
        script._freeze(out)
    assert all((out / name).read_text() == "previous frozen fixture" for name in ("dev.jsonl", "test.jsonl"))
    bad = {**dev, "split": "invalid"}
    write_candidates(out, [bad])
    with pytest.raises(ValueError):
        script._freeze(out)
    write_candidates(out, [dev, dev])
    with pytest.raises(ValueError, match="duplicate"):
        script._freeze(out)


def test_csv_freeze_load_run_save_summary_chain_with_fixture_only(tmp_path: Path) -> None:
    [row] = candidates()
    row["verified"] = "1"  # synthetic fixture, no real candidate approval
    out = tmp_path / "offline-fixture"
    write_candidates(out, [row])
    assert script._freeze(out) == 0
    items = load_benchmark(out / "dev.jsonl")
    [item] = items

    class FixtureSystem:
        name = "offline-fixture"

        def answer(self, question: str) -> SystemAnswer:
            assert "120.123456789" not in question and "P101" not in question
            return SystemAnswer(json.dumps({"record": item.expected_record}), ["P101"])

    results = run_benchmark(items, FixtureSystem())
    assert results[0].correct is True
    save_results(results, out / "results.jsonl")
    saved = json.loads((out / "results.jsonl").read_text())
    assert saved["scores"]["conditions_checked"] is True
    assert saved["scores"]["numeric_record_scored"] is True
    summary = summarize(items, results)
    assert summary["numeric_record_metrics"]["accuracy"] == 1.0
    assert summary["numeric_record_metrics"]["eligible_n"] == 1
