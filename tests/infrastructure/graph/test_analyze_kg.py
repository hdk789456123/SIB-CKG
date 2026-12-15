"""Smoke tests for scripts/analyze_kg.py using a minimal synthetic graph."""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from backend.infrastructure.eval.ledger import LEDGER_FIELDS


def _load_script():
    spec = importlib.util.spec_from_file_location(
        "analyze_kg",
        Path(__file__).resolve().parents[3] / "scripts" / "analyze_kg.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def script():
    return _load_script()


def _write_graph(kg_dir: Path, n: int = 20) -> None:
    """Minimal graph with specific_capacity + average_voltage measurements."""
    kg_dir.mkdir(parents=True, exist_ok=True)
    nodes, edges = [], []
    families = ["layered_oxide", "polyanion", "pba"]
    struct_types = ["P2", "O3", "P2"]
    methods = ["sol-gel", "coprecipitation", "hydrothermal"]
    for i in range(n):
        fam = families[i % len(families)]
        pub_id = f"P{i:03d}"
        mat_id = f"mat:{i}"
        meas_cap_id = f"meas_cap:{i}"
        meas_volt_id = f"meas_volt:{i}"
        ev_id = f"ev:{i}"
        meth_id = f"meth:{i}"
        nodes += [
            {"id": f"Publication:{pub_id}", "_label": "Publication", "_key": pub_id},
            {
                "id": f"Material:{mat_id}", "_label": "Material", "_key": mat_id,
                "label": f"NaM{i}O2", "formula": f"Na0.{i%9+1}MO2", "canonical": f"NaM{i}",
                "family": fam, "structure_type": struct_types[i % len(struct_types)],
                "mentions": [f"NM{i}"],
            },
            {
                "id": f"Measurement:{meas_cap_id}", "_label": "Measurement", "_key": meas_cap_id,
                "paper_id": pub_id, "property": "specific_capacity",
                "value": 100.0 + i * 2, "unit": "mAh/g",
                "current_density_mA_g": 20.0 + i * 5,
                "cycle_number": 50 + i * 10, "voltage_high_V": 4.0 + (i % 4) * 0.1,
                "grounding_status": "pass",
            },
            {
                "id": f"Measurement:{meas_volt_id}", "_label": "Measurement", "_key": meas_volt_id,
                "paper_id": pub_id, "property": "average_voltage",
                "value": 3.2 + (i % 6) * 0.1, "unit": "V", "grounding_status": "pass",
            },
            {
                "id": f"Evidence:{ev_id}", "_label": "Evidence", "_key": ev_id,
                "modality": "text", "quotes": [f"delivers {100+i*2} mAh/g"],
            },
            {
                "id": f"Method:{meth_id}", "_label": "Method", "_key": meth_id,
                "name": methods[i % len(methods)],
            },
        ]
        edges += [
            {"source": f"Material:{mat_id}", "relation": "HAS_MEASUREMENT", "target": f"Measurement:{meas_cap_id}"},
            {"source": f"Material:{mat_id}", "relation": "HAS_MEASUREMENT", "target": f"Measurement:{meas_volt_id}"},
            {"source": f"Measurement:{meas_cap_id}", "relation": "SUPPORTED_BY", "target": f"Evidence:{ev_id}"},
            {"source": f"Material:{mat_id}", "relation": "REPORTED_IN", "target": f"Publication:{pub_id}"},
            {"source": f"Material:{mat_id}", "relation": "SYNTHESIZED_BY", "target": f"Method:{meth_id}"},
        ]
    with (kg_dir / "nodes.jsonl").open("w") as fh:
        for node in nodes:
            fh.write(json.dumps(node) + "\n")
    with (kg_dir / "edges.jsonl").open("w") as fh:
        for edge in edges:
            fh.write(json.dumps(edge) + "\n")


def _write_years(years_path: Path, n: int = 20) -> None:
    years_path.parent.mkdir(parents=True, exist_ok=True)
    with years_path.open("w") as fh:
        for i in range(n):
            fh.write(json.dumps({
                "paper_id": f"P{i:03d}", "doi": f"10.0/{i}",
                "year": 2020 + i % 5, "journal": "Test Journal", "err": "",
            }) + "\n")


def test_measurement_frame_joins_correctly(script, tmp_path):
    kg_dir = tmp_path / "data" / "kg" / "v_test"
    _write_graph(kg_dir, n=6)
    nodes, edges = script._load_graph.__wrapped__(kg_dir) if hasattr(script._load_graph, "__wrapped__") else _direct_load(kg_dir)
    frame = script.measurement_frame(nodes, edges)
    assert len(frame) == 12  # 6 capacity + 6 voltage
    cap = frame[frame["property"] == "specific_capacity"]
    assert len(cap) == 6
    assert set(cap["family"].unique()) <= {"layered_oxide", "polyanion", "pba"}


def _direct_load(kg_dir: Path):
    nodes = {}
    for line in (kg_dir / "nodes.jsonl").read_text().splitlines():
        if line.strip():
            n = json.loads(line)
            nodes[n["id"]] = n
    edges = [json.loads(line) for line in (kg_dir / "edges.jsonl").read_text().splitlines() if line.strip()]
    return nodes, edges


def test_main_produces_figures_and_numbers(script, tmp_path, monkeypatch):
    kg_dir = tmp_path / "data" / "kg" / "v_test"
    years_path = tmp_path / "data" / "processed" / "publication_years.jsonl"
    fig_base = tmp_path / "outputs" / "figures" / "kg"
    numbers_csv = tmp_path / "outputs" / "thesis" / "numbers.csv"
    numbers_csv.parent.mkdir(parents=True)
    existing = ",".join(LEDGER_FIELDS) + "\nold,0.8,ratio,旧命令,old.csv,2026-12-11,3,measured\n"
    numbers_csv.write_text(existing, encoding="utf-8")
    _write_graph(kg_dir, n=24)
    _write_years(years_path, n=24)
    monkeypatch.setattr(script, "KG_DIR", tmp_path / "data" / "kg")
    monkeypatch.setattr(script, "YEARS_PATH", years_path)
    monkeypatch.setattr(script, "FIG_BASE", fig_base)
    monkeypatch.setattr(script, "NUMBERS_CSV", numbers_csv)
    rc = script.main(["--version", "v_test", "--top-materials", "2", "--min-points", "1", "--update-ledger"])
    assert rc == 0
    out_dir = fig_base / "v_test"
    pngs = list(out_dir.glob("*.png"))
    assert len(pngs) >= 4, f"expected ≥4 figures, got {len(pngs)}: {[p.name for p in pngs]}"
    summary = json.loads((out_dir / "analysis_summary.json").read_text())
    assert summary["measurements"] > 0
    assert summary["papers"] > 0
    assert numbers_csv.read_text(encoding="utf-8").startswith(existing)
    nums = {r["metric"]: r["value"] for r in csv.DictReader(numbers_csv.open())}
    assert "r3_kg_measurements_v_test" in nums
    assert int(nums["r3_kg_measurements_v_test"]) >= 24
    assert summary["figure_count"] == len(pngs)
    assert summary["figure_target_met"] == (len(pngs) >= 8)


def test_main_returns_1_when_graph_missing(script, tmp_path, monkeypatch):
    monkeypatch.setattr(script, "KG_DIR", tmp_path / "data" / "kg")
    rc = script.main(["--version", "nonexistent"])
    assert rc == 1


def test_band_helper(script):
    assert script._band(15.0, [(0, 10), (10, 100)]) == "10-100"
    assert script._band(0.5, [(0, 10), (10, 100)]) == "0-10"
    assert script._band(None, [(0, 10)]) is None
    assert script._band(1000, [(0, 100), (100, 10**9)]) == ">100"


def test_structure_bucket(script):
    assert script._structure_bucket("P2") == "P2"
    assert script._structure_bucket("O3") == "O3"
    assert script._structure_bucket("P2/O3 intergrowth") == "mixed/other"
    assert script._structure_bucket(None) == "mixed/other"


def test_sparse_ticks_preserve_endpoints_without_overcrowding(script):
    assert script._sparse_tick_positions(5) == [0, 1, 2, 3, 4]
    ticks = script._sparse_tick_positions(236)
    assert len(ticks) == 12 and ticks[0] == 0 and ticks[-1] == 235


def test_doping_summary_separates_cycle_and_current_conditions(script):
    import pandas as pd

    rows = [
        {"dopants": ["Ti"], "value": 90, "cycle_number": 100, "current_density_mA_g": 10, "c_rate": None},
        {"dopants": ["Ti"], "value": 20, "cycle_number": 100, "current_density_mA_g": 500, "c_rate": None},
        {"dopants": ["Ti"], "value": 50, "cycle_number": 300, "current_density_mA_g": 10, "c_rate": None},
        {"dopants": ["Ti"], "value": 80, "cycle_number": 100, "current_density_mA_g": None, "c_rate": 0.1},
        {"dopants": ["Ti"], "value": 99, "cycle_number": 100, "current_density_mA_g": None, "c_rate": None},
    ]
    groups = script.doping_summary(pd.DataFrame(rows))
    assert len(groups) == 4
    assert set(groups["median"]) == {90, 20, 50, 80}
    assert set(groups["current_band"]) == {"mA/g:0-20", "mA/g:100-1000", "C:0-0.2"}
    assert groups["count"].sum() == 4  # unknown current is excluded from controlled comparison


def test_dispersion_accepts_missing_cycle_values(script, tmp_path, monkeypatch):
    kg_dir = tmp_path / "kg" / "v_test"
    _write_graph(kg_dir, n=6)
    nodes, edges = _direct_load(kg_dir)
    caps = [n for n in nodes.values() if n.get("property") == "specific_capacity"]
    for n in caps:
        n["cycle_number"] = None
    caps[0]["cycle_number"] = 100  # forces a numeric pandas column with NaNs for missing values
    (kg_dir / "nodes.jsonl").write_text("".join(json.dumps(n) + "\n" for n in nodes.values()))
    monkeypatch.setattr(script, "KG_DIR", tmp_path / "kg")
    monkeypatch.setattr(script, "FIG_BASE", tmp_path / "figures")
    monkeypatch.setattr(script, "YEARS_PATH", tmp_path / "no_years.jsonl")
    monkeypatch.setattr(script, "NUMBERS_CSV", tmp_path / "numbers.csv")
    assert script.main(["--version", "v_test", "--top-materials", "6", "--min-points", "1"]) == 0


@pytest.mark.parametrize("update_ledger", [False, True], ids=["default", "opt_in"])
@pytest.mark.parametrize("ledger_exists", [False, True], ids=["absent", "existing"])
def test_cli_writes_ledger_only_with_explicit_opt_in(tmp_path, update_ledger, ledger_exists):
    """Execute the unchanged CLI source in a temporary project; never touch real outputs."""
    project_root = Path(__file__).resolve().parents[3]
    cli_root = tmp_path / "cli_project"
    cli_script = cli_root / "scripts" / "analyze_kg.py"
    cli_script.parent.mkdir(parents=True)
    shutil.copyfile(project_root / "scripts" / "analyze_kg.py", cli_script)
    _write_graph(cli_root / "data" / "kg" / "v_test", n=6)
    _write_years(cli_root / "data" / "processed" / "publication_years.jsonl", n=6)
    numbers_csv = cli_root / "outputs" / "thesis" / "numbers.csv"
    existing = (
        ",".join(LEDGER_FIELDS) + "\n"
        "old,0.8,ratio,旧命令,old.csv,2026-12-11,3,measured\n"
    ).encode("utf-8")
    if ledger_exists:
        numbers_csv.parent.mkdir(parents=True)
        numbers_csv.write_bytes(existing)
    command = [sys.executable, str(cli_script), "--version", "v_test",
               "--top-materials", "1", "--min-points", "1"]
    if update_ledger:
        command.append("--update-ledger")
    env = {
        **os.environ,
        "PYTHONPATH": str(project_root) + os.pathsep + os.environ.get("PYTHONPATH", ""),
        "MPLCONFIGDIR": str(tmp_path / "matplotlib"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    completed = subprocess.run(command, cwd=cli_root, env=env, capture_output=True, text=True, timeout=60)
    assert completed.returncode == 0, completed.stderr
    out_dir = cli_root / "outputs" / "figures" / "kg" / "v_test"
    summary = json.loads((out_dir / "analysis_summary.json").read_text(encoding="utf-8"))
    assert summary["measurements"] == 12
    assert summary["papers"] == 6
    assert summary["figure_count"] == len(list(out_dir.glob("*.png")))
    assert summary["figure_count"] >= 4
    if update_ledger:
        with numbers_csv.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        recorded = next(row for row in rows if row["metric"] == "r3_kg_measurements_v_test")
        assert recorded["value"] == "12"
        assert "--update-ledger" in recorded["source_command"]
        if ledger_exists:
            assert numbers_csv.read_bytes().startswith(existing)
    elif ledger_exists:
        assert numbers_csv.read_bytes() == existing
    else:
        assert not numbers_csv.exists()
        assert not numbers_csv.parent.exists()
