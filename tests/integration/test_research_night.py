"""Offline orchestration checks; all subprocesses and project paths are isolated."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def night(tmp_path: Path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "research_night", Path(__file__).resolve().parents[2] / "scripts/run_research_night.py",
    )
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(script, "PROJECT_ROOT", tmp_path)
    for relative in (
        "docs/HANDOFF_CODEX.md",
        "docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md",
        "docs/thesis_planning/2026-12-12-code-and-plan-audit.md",
        "outputs/thesis/experiment_log.md",
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"Original content: {relative}\n", encoding="utf-8")
    script.snapshot = tmp_path / "input_snapshot.jsonl"
    script.snapshot.write_text("".join(json.dumps(row) + "\n" for row in _snapshot_rows()))
    return script


def _snapshot_rows():
    return [{"paper_id": paper_id, "replay_config": {
        "model": "qwen3.7-plus", "prompt_version": "extract_v2",
        "batch_char_budget": budget, "modalities": ["caption", "table", "text"],
    }} for paper_id, budget in (("P101", 6000), ("P0543", 2000))]


def _main(night, args=None):
    return night.main(["--lora-input-snapshot", str(night.snapshot), *(args or [])])


def _source(night, name="current", version="current-v3") -> Path:
    run = night.PROJECT_ROOT / "outputs/runs" / f"20261212_r2_full_corpus_{name}"
    run.mkdir(parents=True, exist_ok=True)
    (run / "manifest.json").write_text(json.dumps({
        "postprocess_version": version, "finished_at": "2026-12-12T20:00:00+08:00",
        "paper_ids": ["P101", "P0543"], "failed_batches": 0, "failed_papers": [],
    }))
    for name in ("materials.jsonl", "predictions.jsonl"):
        (run / name).write_text("")
    if version == "current-v3":
        rows = _snapshot_rows()
        for row in rows:
            row.update(source_manifest=str(run / "manifest.json"),
                       source_manifest_sha256=hashlib.sha256((run / "manifest.json").read_bytes()).hexdigest())
        night.snapshot.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return run


def _progress(**overrides):
    return {
        "postprocess_version": "current-v3", "candidates": 2, "complete": 2,
        "remaining": 0, "blocked_papers": [], "recorded_cost_cny": 0.1, **overrides,
    }


def _mock_processes(monkeypatch, night, progress=None, *, extraction_code=0,
                    fail_stage=None, stop_after=None, selected_override=None, export_selected=True,
                    audit_override=None, tamper=None, tamper_after_model=False,
                    change_selected_after_model=False):
    progress = _progress() if progress is None else progress
    calls = []

    def run(command, **kwargs):
        command = list(command)
        calls.append((command, kwargs))
        if "--status-json" in command:
            return SimpleNamespace(returncode=0, stdout=json.dumps(progress))
        script = command[1]
        if script == "scripts/supervise_extraction.sh":
            return SimpleNamespace(returncode=extraction_code)
        if script == "scripts/build_kg.py" and export_selected:
            selected = Path(command[command.index("--export-selected-run") + 1])
            selected.mkdir(parents=True, exist_ok=True)
            sources = [command[index + 1] for index, value in enumerate(command) if value == "--run-dir"]
            manifest = {
                "postprocess_version": progress.get("postprocess_version"),
                "paper_ids": ["P101", "P0543"],
                "paper_sources": {paper_id: sources[0] if sources else "missing"
                                  for paper_id in ("P101", "P0543")}, "papers": 2,
                "corpus_complete": progress.get("remaining") == 0,
                "finished_at": "2026-12-12T20:00:00+08:00",
            }
            manifest.update(selected_override or {})
            (selected / "manifest.json").write_text(json.dumps(manifest))
            for name in ("materials.jsonl", "predictions.jsonl", "predictions_grounded.jsonl"):
                (selected / name).write_text("")
        if script == "scripts/prepare_lora_data.py":
            data_dir = Path(command[command.index("--out-dir") + 1])
            data_dir.mkdir(parents=True, exist_ok=True)
            snapshot = Path(command[command.index("--input-snapshot") + 1])
            snapshot_bytes = snapshot.read_bytes()
            digest = hashlib.sha256(snapshot_bytes).hexdigest()
            (data_dir / "input_snapshot.jsonl").write_bytes(snapshot_bytes)
            for filename in ("train.jsonl", "val.jsonl", "provenance.jsonl", "summary.json"):
                (data_dir / filename).write_text("{}\n")
            manifest = {
                "source_config": {
                    "model": command[command.index("--model") + 1],
                    "prompt_version": command[command.index("--prompt-version") + 1],
                    "replay_source": "input_snapshot", "input_snapshot_sha256": digest,
                    "cache_path": "data/cache/teacher.sqlite",
                },
                "source_inputs": {"input_snapshot": {"path": str(snapshot), "sha256": digest}},
                "files": {"input_snapshot.jsonl": {"sha256": digest}},
            }
            manifest["files"].update({path.name: {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                                      for path in data_dir.iterdir()})
            (data_dir / "file_manifest.json").write_text(json.dumps(manifest))
        if script == "scripts/audit_lora_data.py":
            data_dir = Path(command[command.index("--data-dir") + 1])
            audit_dir = Path(command[command.index("--out-dir") + 1])
            audit_dir.mkdir(parents=True, exist_ok=True)
            report = {
                "policy_version": "r7_source_candidate_v2", "artifact_status": "candidate_only",
                "quality_certified": False, "training_authorized": False,
                "material_condition_claim_support": "not_assessed",
                "api_calls": 0, "gpu_training": False, "errors_n": 0, "technical_pass": True,
                "checks": 20, "issues": [],
                "data_dir": str(data_dir.resolve()), **(audit_override or {}),
            }
            (audit_dir / "audit.json").write_text(json.dumps(report))
            if tamper in {"snapshot", "copy", "manifest", "train", "provenance"}:
                target = {"snapshot": night.snapshot, "copy": data_dir / "input_snapshot.jsonl",
                          "manifest": data_dir / "file_manifest.json", "train": data_dir / "train.jsonl",
                          "provenance": data_dir / "provenance.jsonl"}[tamper]
                target.write_bytes(target.read_bytes() + b" ")
            elif tamper in {"missing_audit", "missing_manifest", "missing_copy"}:
                target = {"missing_audit": audit_dir / "audit.json",
                          "missing_manifest": data_dir / "file_manifest.json",
                          "missing_copy": data_dir / "input_snapshot.jsonl"}[tamper]
                target.unlink()
            elif tamper == "audit_symlink":
                evidence = audit_dir / "elsewhere.json"
                (audit_dir / "audit.json").rename(evidence)
                (audit_dir / "audit.json").symlink_to(evidence)
            elif tamper == "undeclared":
                (data_dir / "unbound.jsonl").write_text("{}\n")
            elif tamper == "candidate_symlink":
                target = data_dir / "train.jsonl"
                target.unlink()
                target.symlink_to(data_dir / "val.jsonl")
        if tamper_after_model and script == "scripts/train_property_models.py":
            for target in (night.PROJECT_ROOT / "outputs/overnight").glob(f"*/lora_data/{tamper_after_model}.jsonl"):
                target.write_bytes(target.read_bytes() + b" ")
        if change_selected_after_model and script == "scripts/train_property_models.py":
            selected = Path(command[command.index("--run-dir") + 1])
            path = selected / "manifest.json"
            manifest = json.loads(path.read_text())
            if change_selected_after_model == "selected":
                manifest["paper_sources"]["P101"] = str(night.PROJECT_ROOT / "unapproved")
                path.write_text(json.dumps(manifest))
            else:
                path = Path(manifest["paper_sources"]["P101"]) / "manifest.json"
                path.write_bytes(path.read_bytes() + b" ")
        if stop_after and script == stop_after:
            stop = night.PROJECT_ROOT / "outputs/runs/STOP_FULL_EXTRACTION"
            stop.parent.mkdir(parents=True, exist_ok=True)
            stop.touch()
        return SimpleNamespace(returncode=1 if script == fail_stage else 0)

    monkeypatch.setattr(night.subprocess, "run", run)
    return calls


def _state(night):
    latest = json.loads((night.PROJECT_ROOT / "outputs/overnight/latest.json").read_text())
    run_dir = night.PROJECT_ROOT / latest["run_dir"]
    return json.loads((run_dir / "status.json").read_text()), run_dir


def test_complete_pipeline_uses_only_current_sources_and_selected_ml_input(night, monkeypatch):
    current = _source(night)
    legacy = _source(night, "legacy", "old-v2")
    calls = _mock_processes(monkeypatch, night)
    assert _main(night, []) == 0
    state, run_dir = _state(night)
    assert state["status"] == "completed_offline_jobs"
    assert state["graph_version"] == "v2.0"
    graph = next(command for command, _ in calls if command[1] == "scripts/build_kg.py")
    assert str(current) in graph and str(legacy) not in graph
    assert "--require-complete" in graph and "--allow-legacy-runs" not in graph
    models = [command for command, _ in calls if command[1] == "scripts/train_property_models.py"]
    assert len(models) == 4
    assert {command[command.index("--property") + 1] for command in models} == {"specific_capacity", "capacity_retention"}
    assert sum("--include-ungrounded" in command for command in models) == 2
    for command in models:
        assert command.count("--run-dir") == 1
        assert command[command.index("--run-dir") + 1] == str(run_dir / "selected_run")
    sample = next(command for command, _ in calls if command[1] == "scripts/kg_quality_sample.py")
    assert "--score" not in sample
    assert sample[sample.index("--n") + 1] == "200"
    analysis = next(command for command, _ in calls if command[1] == "scripts/analyze_kg.py")
    assert "--update-ledger" not in analysis
    assert {command[1] for command, _ in calls} <= {
        "scripts/supervise_extraction.sh", "scripts/run_full_extraction.py", "scripts/build_kg.py",
        "scripts/kg_quality_sample.py", "scripts/analyze_kg.py", "scripts/train_property_models.py",
        "scripts/prepare_lora_data.py", "scripts/audit_lora_data.py",
    }
    for command, kwargs in calls:
        assert kwargs["env"]["USE_TORCH"] == "0", command
        assert kwargs["env"]["USE_TF"] == "0", command
        assert kwargs["env"]["USE_FLAX"] == "0", command


def test_unique_version_option_preserves_formal_graph_snapshot(night, monkeypatch):
    current = _source(night)
    calls = _mock_processes(monkeypatch, night)
    assert _main(night, ["--skip-extraction", "--unique-version"]) == 0
    state, _ = _state(night)
    assert state["graph_version"].startswith("v2.0-reproduce-")
    graph = next(command for command, _ in calls if command[1] == "scripts/build_kg.py")
    assert graph[graph.index("--version") + 1] == state["graph_version"]
    assert str(current) in graph


def test_partial_input_builds_preview_without_claiming_completion(night, monkeypatch):
    _source(night)
    calls = _mock_processes(monkeypatch, night, _progress(candidates=3, complete=2, remaining=1))
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "preview_with_open_items"
    assert state["graph_version"].startswith("v2.0-preview-")
    graph = next(command for command, _ in calls if command[1] == "scripts/build_kg.py")
    assert "--require-complete" not in graph
    assert all(command[1] != "scripts/supervise_extraction.sh" for command, _ in calls)


@pytest.mark.parametrize("progress", [
    {}, {"candidates": 1, "complete": 1, "remaining": 0},
    _progress(candidates=2, complete=1, remaining=0),
    _progress(candidates="1"), _progress(remaining=-1),
])
def test_missing_or_inconsistent_progress_is_explicitly_blocked(night, monkeypatch, progress):
    _source(night)
    calls = _mock_processes(monkeypatch, night, progress)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_extraction_status"
    assert state["error"]
    assert state["stages"] == []
    assert len(calls) == 1  # read-only status query, no downstream command


def test_zero_complete_papers_is_blocked(night, monkeypatch):
    calls = _mock_processes(monkeypatch, night, _progress(candidates=2, complete=0, remaining=2))
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_no_complete_papers"
    assert state["stages"] == [] and len(calls) == 1


def test_no_current_version_sources_does_not_try_a_graph_build(night, monkeypatch):
    _source(night, "legacy", "old-v2")
    calls = _mock_processes(monkeypatch, night)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_graph_sources"
    assert len(calls) == 1


@pytest.mark.parametrize("override", [
    {"postprocess_version": "old-v2"}, {"paper_sources": {}}, {"papers": 0},
    {"corpus_complete": False},
])
def test_invalid_selected_export_blocks_models(night, monkeypatch, override):
    _source(night)
    calls = _mock_processes(monkeypatch, night, selected_override=override)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_selected_run"
    assert all(command[1] != "scripts/train_property_models.py" for command, _ in calls)


def test_missing_selected_export_blocks_every_offline_consumer(night, monkeypatch):
    _source(night)
    calls = _mock_processes(monkeypatch, night, export_selected=False)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_selected_run"
    assert state["stages"][-1]["status"] == "invalid_output"
    assert len(calls) == 2  # status + graph only


def test_selected_manifest_must_be_a_json_object(night, tmp_path):
    selected = tmp_path / "selected"
    selected.mkdir()
    (selected / "manifest.json").write_text("[]")
    with pytest.raises(ValueError, match="JSON object"):
        night.validate_selected_run(selected, _progress(), [], complete=True)


def test_failed_status_read_is_blocked_instead_of_starting_consumers(night, monkeypatch):
    def fail_status(*args, **kwargs):
        raise night.subprocess.CalledProcessError(1, ["python", "status"])

    monkeypatch.setattr(night.subprocess, "run", fail_status)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_extraction_status"
    assert state["stages"] == []


def test_stopfile_before_start_prevents_all_subprocesses(night, monkeypatch):
    stop = night.PROJECT_ROOT / "outputs/runs/STOP_FULL_EXTRACTION"
    stop.parent.mkdir(parents=True)
    stop.touch()
    calls = _mock_processes(monkeypatch, night)
    assert _main(night, ["--skip-extraction"]) == 5
    state, _ = _state(night)
    assert state["status"] == "stopped" and calls == []


def test_stopfile_between_stages_prevents_every_following_stage(night, monkeypatch):
    _source(night)
    calls = _mock_processes(monkeypatch, night, stop_after="scripts/build_kg.py")
    assert _main(night, ["--skip-extraction"]) == 5
    state, _ = _state(night)
    assert state["status"] == "stopped"
    assert [stage["name"] for stage in state["stages"]] == ["graph"]
    assert len(calls) == 2


def test_stopfile_after_first_model_prevents_remaining_models(night, monkeypatch):
    _source(night)
    calls = _mock_processes(monkeypatch, night, stop_after="scripts/train_property_models.py")
    assert _main(night, ["--skip-extraction"]) == 5
    state, _ = _state(night)
    assert state["status"] == "stopped"
    assert sum(command[1] == "scripts/train_property_models.py" for command, _ in calls) == 1
    assert any(command[1] == "scripts/prepare_lora_data.py" for command, _ in calls)


def test_supervisor_graceful_stop_does_not_start_offline_jobs(night, monkeypatch):
    calls = _mock_processes(monkeypatch, night, extraction_code=5)
    assert _main(night, []) == 5
    state, _ = _state(night)
    assert state["status"] == "stopped" and len(calls) == 1


@pytest.mark.parametrize("exit_code", [1, 2, 127])
def test_failed_or_locked_extraction_blocks_following_jobs(night, monkeypatch, exit_code):
    _source(night)
    calls = _mock_processes(monkeypatch, night, extraction_code=exit_code)
    assert _main(night, []) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_extraction"
    assert len(calls) == 1


@pytest.mark.parametrize("exit_code", [3, 4])
def test_budget_or_isolated_paper_failures_continue_only_as_offline_preview(night, monkeypatch, exit_code):
    _source(night)
    calls = _mock_processes(
        monkeypatch, night, _progress(candidates=3, complete=2, remaining=1), extraction_code=exit_code,
    )
    assert _main(night, []) == 2
    state, _ = _state(night)
    assert state["status"] == "preview_with_open_items"
    assert state["stages"][0]["status"] == "partial"
    assert state["graph_version"].startswith("v2.0-preview-")
    graph = next(command for command, _ in calls if command[1] == "scripts/build_kg.py")
    assert "--require-complete" not in graph
    assert sum(command[1] == "scripts/supervise_extraction.sh" for command, _ in calls) == 1
    assert sum(command[1] == "scripts/train_property_models.py" for command, _ in calls) == 4


def test_failed_offline_stage_does_not_claim_completion(night, monkeypatch):
    _source(night)
    _mock_processes(monkeypatch, night, fail_stage="scripts/train_property_models.py")
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "failed_offline_jobs"
    assert len(state["failed_stages"]) == 4


def test_stage_updates_replace_managed_sections_and_preserve_original_documents(night, monkeypatch):
    _source(night)
    _mock_processes(monkeypatch, night)
    assert _main(night, ["--skip-extraction"]) == 0
    state, run_dir = _state(night)
    for path in (
        night.PROJECT_ROOT / "docs/HANDOFF_CODEX.md",
        night.PROJECT_ROOT / "docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md",
        night.PROJECT_ROOT / "outputs/thesis/experiment_log.md",
    ):
        content = path.read_text()
        assert content.startswith(f"Original content: {path.relative_to(night.PROJECT_ROOT)}\n")
        assert content.count(night.BEGIN) == content.count(night.END) == 1
        assert "lora_data" in content
        assert state["status"] in content
    assert len(list(run_dir.glob("*.log"))) == len(state["stages"])


def test_existing_audit_sample_is_preserved_without_resampling_or_scoring(night, monkeypatch):
    _source(night)
    sample = night.PROJECT_ROOT / "outputs/kg_quality/v2.0/sample.csv"
    sample.parent.mkdir(parents=True)
    original = "measurement_id,correct,note\nm1,1,human confirmed\nm2,0,human rejected\nm3,,pending\n"
    sample.write_text(original, encoding="utf-8")
    calls = _mock_processes(monkeypatch, night)
    assert _main(night, ["--skip-extraction"]) == 0
    state, _ = _state(night)
    stage = next(stage for stage in state["stages"] if stage["name"] == "triple_sample")
    assert stage["status"] == "preserved_existing"
    assert stage["sample_path"] == "outputs/kg_quality/v2.0/sample.csv"
    assert stage["sample_rows"] == 3
    assert stage["judged_rows"] == 2
    assert stage["correct_column_present"] is True
    assert sample.read_text(encoding="utf-8") == original
    assert all(command[1] != "scripts/kg_quality_sample.py" for command, _ in calls)


def test_snapshot_teacher_hash_budget_and_audit_are_pinned_before_models(night, monkeypatch):
    _source(night)
    original = night.snapshot.read_bytes()
    monkeypatch.setenv("EXTRACTION_MODEL", "ambient-configuration-must-not-win")
    calls = _mock_processes(monkeypatch, night)
    assert _main(night, ["--skip-extraction", "--lora-model", "qwen3.7-plus",
                         "--lora-prompt-version", "extract_v2"]) == 0
    state, run_dir = _state(night)
    replay = state["r7"]
    assert replay["input_snapshot"] == str(night.snapshot.resolve())
    assert replay["input_snapshot_sha256"] == hashlib.sha256(original).hexdigest()
    assert replay["model"] == "qwen3.7-plus" and replay["prompt_version"] == "extract_v2"
    assert replay["artifact_status"] == "candidate_only"
    assert replay["quality_certified"] is replay["training_authorized"] is False
    assert replay["source_audit_passed"] is replay["technical_checks_passed"] is True
    for key, filename in (("audit_sha256", run_dir / "lora_source_audit/audit.json"),
                          ("file_manifest_sha256", run_dir / "lora_data/file_manifest.json")):
        assert replay[key] == hashlib.sha256(filename.read_bytes()).hexdigest()
    assert (run_dir / "lora_data/input_snapshot.jsonl").read_bytes() == original
    rows = [json.loads(line) for line in original.splitlines()]
    assert next(row for row in rows if row["paper_id"] == "P0543")["replay_config"]["batch_char_budget"] == 2000
    scripts = [command[1] for command, _ in calls]
    assert scripts.index("scripts/prepare_lora_data.py") < scripts.index("scripts/audit_lora_data.py")
    assert scripts.index("scripts/audit_lora_data.py") < scripts.index("scripts/train_property_models.py")
    generation = next(command for command, _ in calls if command[1] == "scripts/prepare_lora_data.py")
    assert generation[generation.index("--input-snapshot") + 1] == str(night.snapshot.resolve())
    assert generation[generation.index("--model") + 1] == "qwen3.7-plus"
    assert generation[generation.index("--prompt-version") + 1] == "extract_v2"
    audit = next(command for command, _ in calls if command[1] == "scripts/audit_lora_data.py")
    assert audit[audit.index("--cache") + 1] == str(night.PROJECT_ROOT / "data/cache/teacher.sqlite")


def test_missing_snapshot_starts_no_subprocess_and_writes_no_status(night, monkeypatch):
    calls = _mock_processes(monkeypatch, night)
    with pytest.raises(SystemExit) as error:
        night.main(["--skip-extraction"])
    assert error.value.code == 2
    assert calls == []
    assert not (night.PROJECT_ROOT / "outputs/overnight").exists()


@pytest.mark.parametrize("content", [
    b"", b"\n", b"{}", b"[]", b"null", b"{invalid}", b"\xff",
    b'{"paper_id":"P101","paper_id":"P101"}',
    b'{"paper_id":"P101","extra":NaN}',
    json.dumps({"paper_id": " ", "replay_config": {}}).encode(),
    json.dumps({"paper_id": "P101"}).encode(),
    ("\n".join(json.dumps(row) for row in [_snapshot_rows()[0]] * 2)).encode(),
])
def test_invalid_snapshot_has_no_output_or_subprocess(night, monkeypatch, content):
    night.snapshot.write_bytes(content)
    calls = _mock_processes(monkeypatch, night)
    with pytest.raises(SystemExit) as error:
        _main(night, ["--skip-extraction"])
    assert error.value.code == 2
    assert calls == []
    assert not (night.PROJECT_ROOT / "outputs/overnight").exists()


@pytest.mark.parametrize(("field", "value"), [
    ("model", ""), ("model", "another-teacher"), ("prompt_version", "another-prompt"),
    ("batch_char_budget", True), ("batch_char_budget", 0), ("modalities", []),
    ("modalities", ["text", "text"]), ("modalities", ["vision"]), ("modalities", [None]),
])
def test_snapshot_config_is_homogeneous_and_valid_before_writes(night, monkeypatch, field, value):
    rows = _snapshot_rows()
    rows[1]["replay_config"][field] = value
    night.snapshot.write_text("\n".join(json.dumps(row) for row in rows))
    calls = _mock_processes(monkeypatch, night)
    with pytest.raises(SystemExit):
        _main(night, ["--skip-extraction"])
    assert calls == []
    assert not (night.PROJECT_ROOT / "outputs/overnight").exists()


@pytest.mark.parametrize("args", [
    ["--lora-model", "wrong"], ["--lora-prompt-version", "wrong"],
    ["--lora-model", ""], ["--lora-prompt-version", ""],
])
def test_snapshot_override_cannot_replace_its_teacher(night, monkeypatch, args):
    calls = _mock_processes(monkeypatch, night)
    with pytest.raises(SystemExit):
        _main(night, args)
    assert calls == []
    assert not (night.PROJECT_ROOT / "outputs/overnight").exists()


@pytest.mark.parametrize("script", ["scripts/prepare_lora_data.py", "scripts/audit_lora_data.py"])
def test_failed_candidate_stage_blocks_all_models(night, monkeypatch, script):
    _source(night)
    calls = _mock_processes(monkeypatch, night, fail_stage=script)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] in {"blocked_lora_data", "blocked_lora_source_audit"}
    assert state["r7"]["source_audit_passed"] is False
    assert all(command[1] != "scripts/train_property_models.py" for command, _ in calls)


@pytest.mark.parametrize("override", [
    {"policy_version": "legacy"}, {"errors_n": False}, {"errors_n": 1},
    {"technical_pass": False}, {"technical_pass": 1}, {"technical_checks_passed": False},
    {"artifact_status": "quality_certified"}, {"quality_certified": True},
    {"training_authorized": True}, {"material_condition_claim_support": "verified"},
    {"api_calls": False}, {"api_calls": 1}, {"gpu_training": True},
    {"data_dir": "/another/candidate"}, {"checks": 0}, {"checks": True},
    {"issues": [{"reason": "unresolved"}]},
])
def test_missing_or_overstated_audit_evidence_blocks_models(night, monkeypatch, override):
    _source(night)
    calls = _mock_processes(monkeypatch, night, audit_override=override)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_lora_source_audit"
    assert state["r7"]["source_audit_passed"] is False
    assert all(command[1] != "scripts/train_property_models.py" for command, _ in calls)


@pytest.mark.parametrize("tamper", [
    "snapshot", "copy", "manifest", "train", "provenance", "missing_audit", "missing_manifest",
    "missing_copy", "audit_symlink", "undeclared", "candidate_symlink",
])
def test_tampered_candidate_or_audit_never_reaches_models(night, monkeypatch, tamper):
    _source(night)
    calls = _mock_processes(monkeypatch, night, tamper=tamper)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_lora_source_audit"
    assert state["r7"]["source_audit_passed"] is False
    assert all(command[1] != "scripts/train_property_models.py" for command, _ in calls)


@pytest.mark.parametrize("filename", ["train", "provenance"])
def test_candidate_changes_after_audit_cannot_claim_completion(night, monkeypatch, filename):
    _source(night)
    _mock_processes(monkeypatch, night, tamper_after_model=filename)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_lora_evidence_changed"
    assert state["r7"]["source_audit_passed"] is False


@pytest.mark.parametrize("wrong_source", ["same_directory_other_filename", "different_directory", "wrong_hash"])
def test_selected_graph_must_use_exact_original_snapshot_manifests(night, monkeypatch, wrong_source):
    current = _source(night)
    rows = [json.loads(line) for line in night.snapshot.read_text().splitlines()]
    if wrong_source == "same_directory_other_filename":
        alternate = current / "other_manifest.json"
        alternate.write_bytes((current / "manifest.json").read_bytes())
        rows[0]["source_manifest"] = str(alternate)
    elif wrong_source == "different_directory":
        alternate = _source(night, "other", "old-v2")
        rows[0]["source_manifest"] = str(alternate / "manifest.json")
    else:
        rows[0]["source_manifest_sha256"] = "0" * 64
    night.snapshot.write_text("\n".join(json.dumps(row) for row in rows))
    calls = _mock_processes(monkeypatch, night)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_selected_run"
    assert all(command[1] != "scripts/train_property_models.py" for command, _ in calls)


@pytest.mark.parametrize("kind", ["empty", "nonempty", "file", "symlink", "symlink_parent"])
def test_existing_or_symlink_run_outputs_are_refused_before_writes(night, monkeypatch, kind):
    target = night.PROJECT_ROOT / "outputs/overnight/already"
    target.parent.mkdir(parents=True)
    if kind in {"empty", "nonempty"}:
        target.mkdir()
        if kind == "nonempty":
            (target / "preserve.txt").write_text("old")
    elif kind == "file":
        target.write_text("old")
    elif kind == "symlink":
        target.symlink_to(night.PROJECT_ROOT / "outside", target_is_directory=True)
    else:
        target.symlink_to(night.PROJECT_ROOT / "outside", target_is_directory=True)
        target = target / "child"
    calls = _mock_processes(monkeypatch, night)
    with pytest.raises(SystemExit):
        _main(night, ["--run-dir", str(target)])
    assert calls == []
    assert not (night.PROJECT_ROOT / "outputs/overnight/latest.json").exists()


@pytest.mark.parametrize("path", ["outputs/overnight", "outputs/other/new", "outputs/overnight/../new"])
def test_run_output_must_be_strictly_below_overnight(night, monkeypatch, path):
    calls = _mock_processes(monkeypatch, night)
    with pytest.raises(SystemExit):
        _main(night, ["--run-dir", path])
    assert calls == []
    assert not (night.PROJECT_ROOT / "outputs/overnight").exists()


def test_explicit_fresh_relative_run_output_and_microsecond_ids(night, monkeypatch):
    _source(night)
    _mock_processes(monkeypatch, night)
    assert _main(night, ["--skip-extraction", "--run-dir", "outputs/overnight/chosen"]) == 0
    state, run_dir = _state(night)
    assert run_dir == night.PROJECT_ROOT / "outputs/overnight/chosen"
    assert len(state["run_id"].rsplit("-", 1)[1]) == 6


def test_standalone_lora_export_has_independent_source_audit(night, monkeypatch):
    calls = _mock_processes(monkeypatch, night)
    assert night.export_lora_candidate(night.snapshot, Path("candidate"), Path("candidate.source_audit")) == 0
    assert [command[1] for command, _ in calls] == [
        "scripts/prepare_lora_data.py", "scripts/audit_lora_data.py",
    ]
    assert not (night.PROJECT_ROOT / "outputs/overnight").exists()


@pytest.mark.parametrize("old_output", ["candidate", "candidate.source_audit"])
def test_standalone_lora_preserves_nonempty_old_outputs(night, monkeypatch, old_output):
    old = night.PROJECT_ROOT / old_output
    old.mkdir()
    marker = old / "preserved.txt"
    marker.write_text("old evidence")
    calls = _mock_processes(monkeypatch, night)
    assert night.export_lora_candidate(night.snapshot, Path("candidate"), Path("candidate.source_audit")) == 2
    assert calls == []
    assert marker.read_text() == "old evidence"


def _make(tmp_path, target, *variables, runner_exit=0):
    fake_python = tmp_path / "fake_python"
    calls_path = tmp_path / "make_calls.jsonl"
    fake_python.write_text(
        f"#!{sys.executable}\nimport json,sys\nfrom pathlib import Path\n"
        f"with Path({str(calls_path)!r}).open('a') as f: f.write(json.dumps(sys.argv[1:])+'\\n')\n"
        f"sys.exit({runner_exit} if sys.argv[1].endswith('run_research_night.py') else 0)\n"
    )
    fake_python.chmod(0o755)
    result = subprocess.run(
        ["make", "-f", str(Path(__file__).resolve().parents[2] / "Makefile"), target,
         f"PY={fake_python}", *variables],
        cwd=tmp_path, env=dict(os.environ), capture_output=True, text=True, check=False,
    )
    calls = [json.loads(line) for line in calls_path.read_text().splitlines()] if calls_path.exists() else []
    return result, calls


@pytest.mark.parametrize("target", ["night", "reproduce", "lora-data"])
def test_make_requires_snapshot_before_any_python_or_asset_export(tmp_path, target):
    result, calls = _make(tmp_path, target)
    assert result.returncode == 2 and calls == []


def test_make_lora_data_requires_explicit_output_before_any_python(tmp_path):
    snapshot = tmp_path / "frozen.jsonl"
    snapshot.write_text("{}")
    result, calls = _make(tmp_path, "lora-data", f"LORA_INPUT_SNAPSHOT={snapshot}")
    assert result.returncode == 2 and calls == []


@pytest.mark.parametrize("target", ["night", "reproduce"])
def test_make_propagates_exact_replay_and_night_arguments(tmp_path, target):
    snapshot = tmp_path / "frozen.jsonl"
    snapshot.write_text("{}")
    result, calls = _make(tmp_path, target, f"LORA_INPUT_SNAPSHOT={snapshot}",
                         "NIGHT_OUT=outputs/overnight/explicit", "NIGHT_ARGS=--per-round 7",
                         "LORA_MODEL=qwen3.7-plus", "LORA_PROMPT_VERSION=extract_v2")
    assert result.returncode == 0
    assert len(calls) == 2 and calls[1][0] == "scripts/export_thesis_assets.py"
    night = calls[0]
    assert night[night.index("--lora-input-snapshot") + 1] == str(snapshot)
    assert night[night.index("--run-dir") + 1] == "outputs/overnight/explicit"
    assert night[night.index("--per-round") + 1] == "7"
    assert night[night.index("--lora-model") + 1] == "qwen3.7-plus"
    assert night[night.index("--lora-prompt-version") + 1] == "extract_v2"
    if target == "reproduce":
        assert "--skip-extraction" in night and "--unique-version" in night


@pytest.mark.parametrize("target", ["night", "reproduce"])
@pytest.mark.parametrize("exit_code", [2, 5])
def test_make_keeps_nonzero_runner_exit_and_skips_asset_export(tmp_path, target, exit_code):
    snapshot = tmp_path / "frozen.jsonl"
    snapshot.write_text("{}")
    result, calls = _make(tmp_path, target, f"LORA_INPUT_SNAPSHOT={snapshot}", runner_exit=exit_code)
    assert result.returncode == 2  # make maps failed recipes to 2
    assert len(calls) == 1 and calls[0][0] == "scripts/run_research_night.py"


def test_make_lora_data_uses_shared_export_and_audit_gate(tmp_path):
    snapshot = tmp_path / "frozen.jsonl"
    snapshot.write_text("{}")
    result, calls = _make(tmp_path, "lora-data", f"LORA_INPUT_SNAPSHOT={snapshot}", "LORA_OUT=candidate")
    assert result.returncode == 0 and len(calls) == 1
    assert calls[0][0] == "-c" and "export_lora_candidate" in calls[0][1]
    assert calls[0][2:5] == [str(snapshot), "candidate", "candidate.source_audit"]


@pytest.mark.parametrize("change", ["extra_snapshot_paper", "missing_snapshot_paper"])
def test_snapshot_and_selected_graph_require_exact_paper_sets(night, monkeypatch, change):
    _source(night)
    rows = [json.loads(line) for line in night.snapshot.read_text().splitlines()]
    if change == "extra_snapshot_paper":
        rows.append({**rows[0], "paper_id": "P9999"})
    else:
        rows = rows[:1]
    night.snapshot.write_text("\n".join(json.dumps(row) for row in rows))
    calls = _mock_processes(monkeypatch, night)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_selected_run"
    assert "exactly the same paper IDs" in state["error"]
    assert all(command[1] not in {"scripts/prepare_lora_data.py", "scripts/train_property_models.py"}
               for command, _ in calls)


@pytest.mark.parametrize("override", [
    {"model": "another-teacher"}, {"prompt_version": "another-prompt"},
    {"model": None}, {"prompt_version": ""},
])
def test_explicit_selected_teacher_must_match_snapshot(night, monkeypatch, override):
    _source(night)
    calls = _mock_processes(monkeypatch, night, selected_override=override)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_selected_run"
    assert "differs from the input snapshot" in state["error"]
    assert all(command[1] not in {"scripts/prepare_lora_data.py", "scripts/train_property_models.py"}
               for command, _ in calls)


def test_matching_explicit_selected_teacher_is_accepted(night, monkeypatch):
    _source(night)
    _mock_processes(monkeypatch, night, selected_override={
        "model": "qwen3.7-plus", "prompt_version": "extract_v2",
    })
    assert _main(night, ["--skip-extraction"]) == 0
    state, _ = _state(night)
    assert state["status"] == "completed_offline_jobs"


@pytest.mark.parametrize("changed_manifest", ["selected", "original_source"])
def test_selected_or_source_changes_after_first_model_stop_remaining_models(night, monkeypatch, changed_manifest):
    _source(night)
    calls = _mock_processes(monkeypatch, night, change_selected_after_model=changed_manifest)
    assert _main(night, ["--skip-extraction"]) == 2
    state, _ = _state(night)
    assert state["status"] == "blocked_selected_evidence_changed"
    assert state["r7"]["source_audit_passed"] is False
    assert sum(command[1] == "scripts/train_property_models.py" for command, _ in calls) == 1
