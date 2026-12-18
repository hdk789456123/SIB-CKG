"""Tests for scripts/kg_quality_sample.py (plan v2, R3)."""

from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import pytest

from backend.infrastructure.eval.ledger import LEDGER_FIELDS


def _load_script(tmp_path: Path):
    spec = importlib.util.spec_from_file_location(
        "kg_quality_sample",
        Path(__file__).resolve().parents[3] / "scripts" / "kg_quality_sample.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def script():
    return _load_script(Path("."))


def _make_graph(tmp_path: Path, n_measurements: int = 20, families=("layered_oxide", "polyanion", "pba")) -> Path:
    """Write minimal nodes.jsonl + edges.jsonl to tmp_path and return it."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    nodes = []
    edges = []
    for i, family in enumerate(families * (n_measurements // len(families) + 1)):
        if i >= n_measurements:
            break
        pub_id = f"P{i:03d}"
        mat_id = f"mat:{i}"
        meas_id = f"meas:{i}"
        ev_id = f"ev:{i}"
        nodes += [
            {"id": f"Publication:{pub_id}", "_label": "Publication", "_key": pub_id},
            {"id": f"Material:{mat_id}", "_label": "Material", "_key": mat_id,
             "label": f"NaM{i}O2", "formula": f"Na0.{i%9+1}MnO2", "canonical": f"NaM{i}",
             "family": family, "mentions": [f"NM{i}"]},
            {"id": f"Measurement:{meas_id}", "_label": "Measurement", "_key": meas_id,
             "paper_id": pub_id, "property": "specific_capacity",
             "value": 100.0 + i, "unit": "mAh/g", "grounding_status": "pass"},
            {"id": f"Evidence:{ev_id}", "_label": "Evidence", "_key": ev_id,
             "modality": "text", "quotes": [f"delivers {100+i} mAh/g"]},
        ]
        edges += [
            {"source": f"Material:{mat_id}", "relation": "HAS_MEASUREMENT", "target": f"Measurement:{meas_id}"},
            {"source": f"Measurement:{meas_id}", "relation": "SUPPORTED_BY", "target": f"Evidence:{ev_id}"},
            {"source": f"Material:{mat_id}", "relation": "REPORTED_IN", "target": f"Publication:{pub_id}"},
        ]
    with (tmp_path / "nodes.jsonl").open("w") as fh:
        for node in nodes:
            fh.write(json.dumps(node) + "\n")
    with (tmp_path / "edges.jsonl").open("w") as fh:
        for edge in edges:
            fh.write(json.dumps(edge) + "\n")
    return tmp_path


def test_build_audit_rows_joins_measurement_evidence_material(script, tmp_path):
    _make_graph(tmp_path, n_measurements=6)
    nodes, edges = script._load_graph.__wrapped__(tmp_path) if hasattr(script._load_graph, "__wrapped__") else _load_nodes_edges(script, tmp_path)
    rows = script._build_audit_rows(nodes, edges)
    assert len(rows) == 6
    assert all(r["property"] == "specific_capacity" for r in rows)
    assert all(r["evidence_quote"] for r in rows)
    assert all(r["family"] in {"layered_oxide", "polyanion", "pba"} for r in rows)


def _load_nodes_edges(script, kg_dir):
    nodes = {}
    for line in (kg_dir / "nodes.jsonl").read_text().splitlines():
        if line.strip():
            node = json.loads(line)
            nodes[node["id"]] = node
    edges = [json.loads(line) for line in (kg_dir / "edges.jsonl").read_text().splitlines() if line.strip()]
    return nodes, edges


def test_stratify_sample_proportional_and_bounded(script, tmp_path):
    _make_graph(tmp_path, n_measurements=30)
    nodes, edges = _load_nodes_edges(script, tmp_path)
    rows = script._build_audit_rows(nodes, edges)
    sampled, counts, alloc = script._stratify_sample(rows, n=15, seed=0)
    assert len(sampled) == 15
    # Each stratum gets at least min(10, actual_count) or its proportional share when
    # the total quota is small (3 families × floor_10 > n=15, so floor is adjusted down).
    for family in counts:
        assert alloc[family] >= 1
        assert alloc[family] <= counts[family]


def test_wilson_ci_matches_expected(script):
    # Wilson CI for 90/100 at z=1.96: approximately [0.825, 0.945].
    low, high = script._wilson_ci(90, 100)
    assert 0.80 < low < 0.88
    assert 0.90 < high < 0.98
    low0, high0 = script._wilson_ci(0, 0)
    assert low0 == 0.0 and high0 == 1.0


def test_sample_never_requests_more_than_the_available_rows(script):
    rows = [{"family": "pba", "measurement_id": str(i)} for i in range(3)]
    sampled, counts, allocation = script._stratify_sample(rows, n=200, seed=42)
    assert len(sampled) == 3 and counts == allocation == {"pba": 3}
    assert script._stratify_sample([], n=200, seed=42) == ([], {}, {})


def test_main_writes_csv_and_stats(script, tmp_path, monkeypatch):
    kg_ver = tmp_path / "data" / "kg" / "v_test"
    out_base = tmp_path / "outputs" / "kg_quality"
    _make_graph(kg_ver, n_measurements=30)
    monkeypatch.setattr(script, "KG_DIR", tmp_path / "data" / "kg")
    monkeypatch.setattr(script, "OUT_BASE", out_base)
    monkeypatch.setattr(script, "NUMBERS_CSV", tmp_path / "numbers.csv")
    rc = script.main(["--version", "v_test", "--n", "12", "--seed", "7"])
    assert rc == 0
    sample_path = out_base / "v_test" / "sample.csv"
    assert sample_path.exists()
    rows = list(csv.DictReader(sample_path.open()))
    assert len(rows) == 12
    assert all("evidence_quote" in row for row in rows)
    assert all(row["correct"] == "" for row in rows)
    stats = json.loads((out_base / "v_test" / "sample_stats.json").read_text())
    assert stats["sample_n"] == 12
    assert stats["total_triples"] == 30


def test_score_computes_precision_and_writes_numbers(script, tmp_path, monkeypatch):
    kg_ver = tmp_path / "data" / "kg" / "v_test"
    out_base = tmp_path / "outputs" / "kg_quality"
    numbers_csv = tmp_path / "numbers.csv"
    existing = ",".join(LEDGER_FIELDS) + "\nold,0.8,ratio,旧命令,old.csv,2026-12-11,3,measured\n"
    numbers_csv.write_text(existing, encoding="utf-8")
    _make_graph(kg_ver, n_measurements=30)
    monkeypatch.setattr(script, "KG_DIR", tmp_path / "data" / "kg")
    monkeypatch.setattr(script, "OUT_BASE", out_base)
    monkeypatch.setattr(script, "NUMBERS_CSV", numbers_csv)
    script.main(["--version", "v_test", "--n", "10"])
    sample_path = out_base / "v_test" / "sample.csv"
    rows = list(csv.DictReader(sample_path.open()))
    # Annotate 8 correct, 2 wrong.
    for i, row in enumerate(rows):
        row["correct"] = "1" if i < 8 else "0"
    with sample_path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    rc = script.main(["--version", "v_test", "--score"])
    assert rc == 0
    nums = list(csv.DictReader(numbers_csv.open()))
    assert numbers_csv.read_text(encoding="utf-8").startswith(existing)
    assert all(set(row) == set(LEDGER_FIELDS) for row in nums)
    by_key = {r["metric"]: r for r in nums}
    assert "r3_triple_precision_v_test" in by_key
    assert abs(float(by_key["r3_triple_precision_v_test"]["value"]) - 0.8) < 0.01
    assert "r3_triple_precision_ci_low_v_test" in by_key
    assert "r3_triple_judged_n_v_test" in by_key
    assert by_key["r3_triple_judged_n_v_test"]["unit"] == "rows"


def test_partial_review_is_rejected_without_publishing_a_precision(script, tmp_path, monkeypatch):
    sample = tmp_path / 'sample.csv'
    sample.write_text('family,correct\npba,1\npba,\n')
    ledger = tmp_path / 'numbers.csv'
    monkeypatch.setattr(script, 'NUMBERS_CSV', ledger)
    assert script._score(sample, 'fixture') == 1
    assert not ledger.exists() and not (tmp_path / 'score.json').exists()


def test_score_reports_family_subsets_and_disclosed_ai_method(script, tmp_path, monkeypatch):
    sample = tmp_path / 'sample.csv'
    sample.write_text('family,correct,review_method\npba,1,AI辅助审核\npba,0,AI辅助审核\nother,1,AI辅助审核\n')
    monkeypatch.setattr(script, 'NUMBERS_CSV', tmp_path / 'numbers.csv')
    assert script._score(sample, 'fixture') == 0
    report = json.loads((tmp_path / 'score.json').read_text())
    assert report['strata']['pba']['precision'] == .5
    assert report['strata']['other']['n'] == 1
    assert report['review_methods'] == {'AI辅助审核': 3}
