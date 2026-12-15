from __future__ import annotations

import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def exporter():
    path = PROJECT_ROOT / "scripts/export_thesis_assets.py"
    spec = importlib.util.spec_from_file_location("export_thesis_assets", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(root: Path, relative: str, content: str | bytes | dict) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    elif isinstance(content, dict):
        path.write_text(json.dumps(content))
    else:
        path.write_text(content)
    return path


def test_export_copies_only_traceable_results_without_modifying_sources(exporter, tmp_path):
    root = tmp_path / "project"
    _write(root, "outputs/thesis/numbers.csv",
           "metric,value,unit,source_command,source_file,date,used_in,status\n"
           "old_f1,0.79,ratio,历史命令,old.csv,2026-12-11,3,historical\n")
    _write(root, "outputs/eval/r2/ablation.csv", "group,f1\nC,0.79\n")
    _write(root, "outputs/eval/r2/C/metrics.json", {"strict": {"f1": 0.79}})
    _write(root, "outputs/eval/r2/C/predictions.jsonl", "raw predictions must stay private")
    _write(root, "outputs/qa/run/workflow_summary.json", {"accuracy": 0.8})
    old = _write(root, "data/kg/old/kg_stats.json", {"source_selection": {"corpus_complete": True}})
    latest = _write(root, "data/kg/preview/kg_stats.json", {"source_selection": {"corpus_complete": False}})
    os.utime(old, ns=(1_000_000_000, 1_000_000_000))
    figure = _write(root, "outputs/figures/kg/preview/fig1.png", b"actual existing png bytes")
    _write(root, "outputs/figures/kg/preview/analysis_summary.json", {"figures": [str(figure)], "figure_count": 1})
    strata = _write(root, "outputs/figures/kg/preview/doping_retention_strata.csv", "dopant,retention\nMg,80\n")
    dispersion = _write(root, "outputs/figures/kg/preview/fig7_dispersion_points.csv", "paper,value\nP1,120\n")
    _write(root, "outputs/overnight/latest.json", {"run_dir": "outputs/overnight/current"})
    _write(root, "outputs/overnight/current/lora_source_audit/audit.json", {
        "technical_pass": True, "quality_certified": False, "training_authorized": False})
    _write(root, "outputs/overnight/current/lora_data/data_summary.json", {"artifact_status": "candidate_only"})
    _write(root, "outputs/overnight/current/lora_data/train.jsonl", "private candidate messages")
    ml = "outputs/overnight/current/ml/specific_capacity/grounded"
    shap = _write(root, f"{ml}/figures/shap_global_bar.png", b"existing explanation png")
    _write(root, f"{ml}/model_card.json", {
        "task": {"property": "specific_capacity"}, "data_filter": "grounded + plausible",
        "explanation": {"method": "shap.TreeExplainer", "figures": [str(shap)]},
    })
    _write(root, f"{ml}/cv_results.json", {"rows": 35})
    _write(root, f"{ml}/interval_validation.json", {"nominal_coverage": 0.8, "summary": {"coverage": 0.72}})
    _write(root, f"{ml}/interval_paper_metrics.csv", "paper_id,coverage\nP1,0.72\n")
    _write(root, f"{ml}/interval_oof_predictions.csv", "detailed predictions are not exported")
    _write(root, f"{ml}/model.pkl", b"do not export executable model binaries")
    _write(root, f"{ml}/modelling_table.csv", "do not export detailed training table")
    _write(root, "data/gold/measurements.csv", "private gold content retained locally")
    _write(root, ".env", "OPENAI_API_KEY=private-value")
    _write(root, "outputs/runs/cache.sqlite3", b"private cache")
    # Even a whitelisted basename must not follow a symlink to private configuration.
    linked = root / "outputs/eval/leak/metrics.json"
    linked.parent.mkdir(parents=True)
    linked.symlink_to(root / ".env")
    before = {p: exporter.sha256(p) for p in root.rglob("*") if p.is_file() and not p.is_symlink()}
    out = tmp_path / "snapshot"
    manifest = exporter.export_assets(root, out)
    assert all(exporter.sha256(path) == digest for path, digest in before.items())
    assert not manifest["final"] and not manifest["gold_freeze_certified"]
    assert not manifest["triple_quality_certified"]
    assert all(manifest["available_components"].values())
    entries = {row["source"]: row for row in manifest["assets"]}
    assert str(latest.relative_to(root)) in entries and str(old.relative_to(root)) not in entries
    assert "partial" in entries[str(latest.relative_to(root))]["interpretation"]
    assert "Historical test" in entries["outputs/eval/r2/ablation.csv"]["interpretation"]
    assert manifest["numbers_ledger_status_counts"] == {"historical": 1}
    assert manifest["gold_measurements_sha256_at_export"] == exporter.sha256(root / "data/gold/measurements.csv")
    assert str(shap.relative_to(root)) in entries
    assert entries[f"{ml}/interval_validation.json"]["kind"] == "property_interval_validation"
    assert "not a coverage guarantee" in entries[f"{ml}/interval_validation.json"]["interpretation"]
    assert f"{ml}/interval_paper_metrics.csv" in entries
    assert f"{ml}/interval_oof_predictions.csv" not in entries
    assert entries["outputs/overnight/current/lora_source_audit/audit.json"]["kind"] == "r7_source_audit"
    assert "training unauthorized" in entries["outputs/overnight/current/lora_source_audit/audit.json"]["interpretation"]
    assert entries["outputs/overnight/current/lora_data/data_summary.json"]["kind"] == "r7_candidate_manifest"
    assert "outputs/overnight/current/lora_data/train.jsonl" not in entries
    assert str(strata.relative_to(root)) in entries
    assert str(dispersion.relative_to(root)) in entries
    assert not any("leak" in source or source.endswith((".env", ".pkl", ".jsonl", ".sqlite3"))
                   or "modelling_table" in source or source.startswith("data/gold") for source in entries)
    for entry in entries.values():
        source = root / entry["source"]
        copied = out / entry["exported_path"]
        assert source.read_bytes() == copied.read_bytes()
        assert exporter.sha256(copied) == entry["sha256"] and entry["final"] is False
    assert "private-value" not in (out / "manifest.json").read_text()
    with pytest.raises(FileExistsError):
        exporter.export_assets(root, out)


def test_no_results_does_not_create_a_success_snapshot(exporter, tmp_path):
    root = tmp_path / "empty"
    root.mkdir()
    out = tmp_path / "snapshot"
    with pytest.raises(ValueError, match="no existing"):
        exporter.export_assets(root, out)
    assert not out.exists()


def test_make_offline_reproduce_preserves_nonzero_exit_and_does_not_export(tmp_path):
    makefile = PROJECT_ROOT / "Makefile"
    _write(tmp_path, "frozen.jsonl", "{}\n")
    stub = tmp_path / "python_stub"
    calls = tmp_path / "calls.jsonl"
    stub.write_text(
        "#!/usr/bin/env python3\nimport json,sys\nfrom pathlib import Path\n"
        f"with Path({str(calls)!r}).open('a') as f: f.write(json.dumps(sys.argv[1:])+'\\n')\n"
        "sys.exit(2 if sys.argv[1].endswith('run_research_night.py') else 0)\n"
    )
    stub.chmod(0o755)
    result = subprocess.run(["make", "-f", str(makefile), "reproduce", f"PY={stub}", "LORA_INPUT_SNAPSHOT=frozen.jsonl"],
                            cwd=tmp_path, capture_output=True, text=True)
    commands = [json.loads(line) for line in calls.read_text().splitlines()]
    assert result.returncode == 2
    assert commands == [["scripts/run_research_night.py", "--skip-extraction", "--unique-version",
                         "--lora-input-snapshot", "frozen.jsonl"]]


def test_make_eval_qa_requires_explicit_benchmark_and_system(tmp_path):
    result = subprocess.run(["make", "-f", str(PROJECT_ROOT / "Makefile"), "eval-qa", "PY=false"],
                            cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 2 and "Set BENCHMARK" in result.stdout
    result = subprocess.run(["make", "-f", str(PROJECT_ROOT / "Makefile"), "eval-qa", "PY=false",
                             "BENCHMARK=approved.jsonl"], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 2 and "Set SYSTEM" in result.stdout


def test_old_eval_targets_default_to_dev_and_explicit_test_never_reuses_history(tmp_path):
    calls = tmp_path / "calls.jsonl"
    stub = tmp_path / "python_stub"
    stub.write_text(
        "#!/usr/bin/env python3\nimport json,sys\nfrom pathlib import Path\n"
        "if sys.argv[1]=='-c': print('20261212-200000-123456'); sys.exit(0)\n"
        f"with Path({str(calls)!r}).open('a') as f: f.write(json.dumps(sys.argv[1:])+'\\n')\n"
    )
    stub.chmod(0o755)
    historical = _write(tmp_path, "outputs/eval/regex_baseline/test/metrics.json", "preserve old test")
    run = tmp_path / "input_run"
    run.mkdir()
    (run / "predictions_grounded.jsonl").write_text("")
    for target in ("extract", "eval-regex", "eval-extraction"):
        result = subprocess.run(["make", "-f", str(PROJECT_ROOT / "Makefile"), target,
                                 f"PY={stub}", f"RUN={run}"], cwd=tmp_path, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
    default_calls = [json.loads(line) for line in calls.read_text().splitlines()]
    assert "test" not in {argument for command in default_calls for argument in command}
    assert default_calls[0][default_calls[0].index("--gold-split") + 1] == "dev"
    for command in default_calls[1:]:
        assert command[command.index("--split") + 1] == "dev"
    calls.write_text("")
    for _ in range(2):
        result = subprocess.run(["make", "-f", str(PROJECT_ROOT / "Makefile"), "eval-regex",
                                 f"PY={stub}", "SPLIT=test"], cwd=tmp_path, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
    explicit = [json.loads(line) for line in calls.read_text().splitlines()]
    directories = [command[command.index("--out-dir") + 1] for command in explicit if "--out-dir" in command]
    assert len(set(directories)) == 2
    assert all(Path(directory).name.startswith("test_") for directory in directories)
    assert historical.read_text() == "preserve old test"


@pytest.mark.parametrize("target", ["night", "reproduce", "lora-data"])
def test_make_replay_targets_require_source_before_any_subprocess(tmp_path, target):
    calls = tmp_path / "calls"
    stub = tmp_path / "python_stub"
    stub.write_text(f"#!/bin/sh\ntouch '{calls}'\n")
    stub.chmod(0o755)
    result = subprocess.run(["make", "-f", str(PROJECT_ROOT / "Makefile"), target, f"PY={stub}"],
                            cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 2
    assert not calls.exists()


def test_latest_path_traversal_cannot_export_private_gold_metadata(exporter, tmp_path):
    root = tmp_path / "project"
    _write(root, "outputs/thesis/numbers.csv", "metric,value\nold,1\n")
    _write(root, "outputs/overnight/latest.json", {"run_dir": "outputs/overnight/../../data/gold/private"})
    _write(root, "outputs/overnight/dummy.txt", "create parent")
    private = _write(root, "data/gold/private/lora_data/data_summary.json", {"private": "gold"})
    traversal = root / "outputs/overnight/../../data/gold/private/lora_data/data_summary.json"
    assert traversal.is_file()
    assert not exporter.safe_source(traversal, root)
    manifest = exporter.export_assets(root, tmp_path / "snapshot")
    assert private.read_text() == '{"private": "gold"}'
    assert not any("data/gold" in row["source"] for row in manifest["assets"])


def test_latest_run_symlink_is_not_resolved_into_allowed_assets(exporter, tmp_path):
    root = tmp_path / "project"
    _write(root, "outputs/thesis/numbers.csv", "metric,value\nold,1\n")
    _write(root, "outputs/overnight/latest.json", {"run_dir": "outputs/overnight/alias"})
    _write(root, "outputs/overnight/real/lora_data/data_summary.json", {"private": "linked"})
    (root / "outputs/overnight/alias").symlink_to(root / "outputs/overnight/real", target_is_directory=True)
    manifest = exporter.export_assets(root, tmp_path / "snapshot")
    assert not any(row["kind"] == "r7_candidate_manifest" for row in manifest["assets"])


@pytest.mark.parametrize("destination", ["outputs/runs/cache/metrics.json", "outputs/private/.env"])
def test_output_internal_symlink_cannot_disguise_private_bytes(exporter, tmp_path, destination):
    root = tmp_path / "project"
    _write(root, "outputs/thesis/numbers.csv", "metric,value\nold,1\n")
    private = _write(root, destination, "PRIVATE CACHE OR CONFIGURATION")
    link = root / "outputs/eval/leak/metrics.json"
    link.parent.mkdir(parents=True)
    link.symlink_to(private)
    assert not exporter.safe_source(link, root)
    manifest = exporter.export_assets(root, tmp_path / "snapshot")
    assert not any("leak" in row["source"] for row in manifest["assets"])
    assert not any("PRIVATE CACHE" in (tmp_path / "snapshot" / row["exported_path"]).read_text()
                   for row in manifest["assets"])
