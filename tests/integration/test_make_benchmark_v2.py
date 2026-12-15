"""Tests for scripts/make_benchmark_v2.py (plan v2, R5).

The generator is held to two rules the thesis depends on: a question never names a paper
id (the benchmark must test the system, not its bookkeeping), and ``--freeze`` refuses to
emit a split until every candidate has been verified by a human.
"""

from __future__ import annotations

import csv
import importlib.util
from pathlib import Path

import pytest

from backend.infrastructure.eval.qa_eval import BenchmarkItem, score_item


def _load_script():
    spec = importlib.util.spec_from_file_location(
        "make_benchmark_v2",
        Path(__file__).resolve().parents[2] / "scripts" / "make_benchmark_v2.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def script():
    return _load_script()


PAPERS_CSV = """paper_id,title,family,split,perf_signal,n_tables,md_path,selection_reason
P101,Paper one,layered_oxide,test,5,0,x.md,t
P102,Paper two,polyanion,dev,5,0,x.md,t
P103,Paper three,pba,test,5,0,x.md,t
"""

MEASUREMENTS_CSV = """paper_id,material_mention,formula,property,value,unit,value_raw,current_density_mA_g,c_rate,voltage_low_V,voltage_high_V,cycle_number,temperature_C,modality,evidence_quote,annotator,notes
P101,NM,NaNi0.5Mn0.5O2,specific_capacity,130,mAh/g,130 mAh/g,,0.1,1.5,4.5,,,text,q,a,
P101,NM,NaNi0.5Mn0.5O2,specific_capacity,98,mAh/g,98 mAh/g,,1,1.5,4.5,,,text,q,a,
P101,NM,NaNi0.5Mn0.5O2,average_voltage,3.6,V,3.6 V,,,,,,,text,q,a,
P102,NVP,Na3V2(PO4)3,capacity_retention,90,%,90 %,1.5,,2,4.0,200,,caption,q,a,
P103,FeHCF,Na2MnFe(CN)6,initial_coulombic_efficiency,88.5,%,88.5 %,50,,1.8,4.2,1,,text,q,a,
"""


@pytest.fixture
def gold(tmp_path, monkeypatch, script):
    papers = tmp_path / "papers.csv"
    measurements = tmp_path / "measurements.csv"
    papers.write_text(PAPERS_CSV, encoding="utf-8")
    measurements.write_text(MEASUREMENTS_CSV, encoding="utf-8")
    monkeypatch.setattr(script, "GOLD_PAPERS", papers)
    monkeypatch.setattr(script, "GOLD_MEASUREMENTS", measurements)
    monkeypatch.setattr(script, "MINERU_DIR", tmp_path / "no_corpus")  # absent -> skip rg
    return tmp_path


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def test_generator_emits_no_paper_ids_and_keeps_gold_values(gold, script):
    out = gold / "v2"
    rc = script.main(["--out-dir", str(out), "--d-limit", "3"])
    assert rc == 0
    rows = _read(out / "candidates.csv")
    assert rows
    assert all(not __import__("re").search(r"\bP\d{3}\b", row["question"]) for row in rows)

    numeric = [row for row in rows if row["category"] == "numeric"]
    assert numeric
    for row in numeric:
        assert row["expected_value"]
        assert row["expected_papers"].startswith("P10")

    # Conditions are phrased as prose, not as a bare rate ("at 20C", "after 1 cycle").
    joined = " ".join(row["question"] for row in rows)
    assert "at 0.1C" in joined or "at 1C" in joined
    assert "after 1 cycle" in joined and "after 1 cycles" not in joined

    # D questions must be marked unanswerable.
    refusals = [row for row in rows if row["category"] == "unanswerable"]
    assert len(refusals) == 3
    assert all(row["answerable"] == "false" for row in refusals)


def test_questions_are_unique(gold, script):
    out = gold / "v2"
    assert script.main(["--out-dir", str(out)]) == 0
    rows = _read(out / "candidates.csv")
    questions = [row["question"] for row in rows]
    assert len(questions) == len(set(questions))


def test_freeze_refuses_unverified_candidates(gold, script):
    out = gold / "v2"
    assert script.main(["--out-dir", str(out)]) == 0
    assert script.main(["--out-dir", str(out), "--freeze"]) == 1
    assert not (out / "dev.jsonl").exists()


def test_freeze_emits_valid_benchmark_items(gold, script):
    out = gold / "v2"
    assert script.main(["--out-dir", str(out)]) == 0
    rows = _read(out / "candidates.csv")
    for row in rows:
        row["verified"] = "1"
    with (out / "candidates.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=script.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    assert script.main(["--out-dir", str(out), "--freeze"]) == 0
    for split in ("dev", "test"):
        items = [
            BenchmarkItem.model_validate_json(line)
            for line in (out / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert items, f"{split} split is empty"
        assert all(item.split == split for item in items)

    test_items = [
        BenchmarkItem.model_validate_json(line)
        for line in (out / "test.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    numeric = [item for item in test_items if item.category == "numeric"]
    assert numeric and numeric[0].expected_value is not None


def test_mechanism_template_is_written(gold, script):
    out = gold / "v2"
    assert script.main(["--out-dir", str(out)]) == 0
    template = out / "mechanism_template.csv"
    assert template.exists()
    rows = _read(template)
    assert rows and all(row["verified"] == "" for row in rows)  # hand-written rubrics


def test_generated_aggregate_numeric_answers_follow_scorer_contract(gold, script):
    rows = script._rate_delta_questions(script._load_measurements(), script._load_papers(), 20)
    assert rows
    for row in rows:
        row["benchmark_id"] = "B001"
        item = BenchmarkItem.model_validate(script._to_item(row, row["split"]))
        assert score_item(item, f"The capacity changes by {row['expected_value']} {row['expected_unit']}.")["correct"] is True


def test_generated_publication_questions_use_citations_as_the_answer(gold, script):
    rows = script._multihop_questions(script._load_measurements(), script._load_papers(), 20)
    assert rows
    for row in rows:
        assert row["expected_items"] == ""
        row["benchmark_id"] = "E001"
        item = BenchmarkItem.model_validate(script._to_item(row, row["split"]))
        assert score_item(item, "See the cited publication.", [row["expected_papers"]])["correct"] is True
        assert score_item(item, "See the cited publication.", [])["correct"] is False


def test_freeze_round_trips_explicit_set_and_tie_aware_rank_without_changing_legacy_rows(gold, script):
    out = gold / "v2-explicit-contract"
    assert script.main(["--out-dir", str(out), "--a-limit", "2", "--b-limit", "2", "--d-limit", "0", "--e-limit", "0"]) == 0
    rows = _read(out / "candidates.csv")
    numeric = next(row for row in rows if row["category"] == "numeric")
    aggregate = next(row for row in rows if row["category"] == "aggregate")
    set_row = {**numeric, "benchmark_id": "S001", "category": "aggregate", "question": "List the candidates.",
               "expected_value": "", "expected_unit": "", "expected_papers": "", "expected_items": "NVP;NFPP",
               "answer_format": "set", "expected_ranking": "", "verified": "1"}
    rank_row = {**aggregate, "benchmark_id": "R001", "question": "Rank the candidates.",
                "split": "dev",
                "expected_value": "", "expected_unit": "", "expected_papers": "", "expected_items": "",
                "answer_format": "rank", "expected_ranking": '[["Na3V2(PO4)3"],["Na2FeP2O7","Na3Fe2(PO4)3"]]',
                "verified": "1"}
    numeric["verified"] = "1"
    with (out / "candidates.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=script.COLUMNS)
        writer.writeheader()
        writer.writerows([numeric, set_row, rank_row])
    assert script.main(["--out-dir", str(out), "--freeze"]) == 0
    dev = [BenchmarkItem.model_validate_json(line) for line in (out / "dev.jsonl").read_text().splitlines() if line]
    assert [(item.answer_format, item.expected_ranking) for item in dev] == [
        (None, None), ("set", None), ("rank", [["Na3V2(PO4)3"], ["Na2FeP2O7", "Na3Fe2(PO4)3"]]),
    ]


@pytest.mark.parametrize("ranking", [
    "not-json", '["A","B"]', '[[],["A"]]', '[["A"],["A","B"]]',
])
def test_freeze_rejects_malformed_explicit_ranking(gold, script, ranking):
    out = gold / "v2-bad-ranking"
    assert script.main(["--out-dir", str(out), "--a-limit", "1", "--b-limit", "1", "--d-limit", "0", "--e-limit", "0"]) == 0
    rows = _read(out / "candidates.csv")
    rows[0].update({"answer_format": "rank", "expected_ranking": ranking, "verified": "1"})
    with (out / "candidates.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=script.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="expected_ranking"):
        script._to_item(rows[0], rows[0]["split"])
