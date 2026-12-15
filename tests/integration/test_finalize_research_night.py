from __future__ import annotations

import importlib
import json
from types import SimpleNamespace

import pytest


@pytest.fixture
def finalizer(tmp_path, monkeypatch):
    try:
        module = importlib.import_module("scripts.finalize_research_night")
    except ModuleNotFoundError as error:
        pytest.fail(f"night finalizer is missing: {error}")
    monkeypatch.setattr(module.night, "PROJECT_ROOT", tmp_path)
    (tmp_path / "outputs/overnight").mkdir(parents=True)
    run_dir = tmp_path / "outputs/overnight/job"
    run_dir.mkdir()
    for relative in module.MANAGED_DOCS:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("Existing research notes.\n")
    return module, run_dir


def _state(run_dir, status="completed_offline_jobs", **extra):
    state = {"run_id": "job", "status": status, "stages": [], "finished_at": "2026-12-12T20:00:00+08:00", **extra}
    (run_dir / "status.json").write_text(json.dumps(state))
    return state


def _mock_export(module, monkeypatch, *, returncode=0, stop_after=False):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        state = json.loads((module.night.PROJECT_ROOT / "outputs/overnight/job/status.json").read_text())
        assert state["status"] == "finalizing_assets"
        if returncode == 0:
            out_dir = module.night.PROJECT_ROOT / command[command.index("--out-dir") + 1]
            out_dir.mkdir(parents=True)
            (out_dir / "manifest.json").write_text('{"asset_count": 7, "final": false}')
        if stop_after:
            stop = module.night.PROJECT_ROOT / "outputs/runs/STOP_FULL_EXTRACTION"
            stop.parent.mkdir(parents=True)
            stop.touch()
        return SimpleNamespace(returncode=returncode)

    monkeypatch.setattr(module.night.subprocess, "run", run)
    return calls


@pytest.mark.parametrize("status", ["completed_offline_jobs", "preview_with_open_items", "failed_offline_jobs", "blocked_graph"])
def test_single_check_exports_once_preserves_prior_headline_and_syncs_docs(finalizer, monkeypatch, status):
    module, run_dir = finalizer
    state = _state(run_dir, status, error="Earlier failure" if status.startswith(("failed", "blocked")) else "")
    calls = _mock_export(module, monkeypatch)
    assert module.check_once(run_dir) == "finalized"
    final = json.loads((run_dir / "status.json").read_text())
    assert final["status"] == status
    assert final["error"] == state["error"]
    assert final["assets"]["returncode"] == 0
    assert final["assets"]["out_dir"] == "outputs/overnight/job/assets"
    assert final["assets"]["manifest"] == "outputs/overnight/job/assets/manifest.json"
    assert final["stages"][-1]["name"] == "thesis_assets"
    assert final["stages"][-1]["returncode"] == 0
    assert "--out-dir" in calls[0]
    assert module.check_once(run_dir) == "already_finalized"
    assert len(calls) == 1
    for relative in module.MANAGED_DOCS:
        text = (module.night.PROJECT_ROOT / relative).read_text()
        assert "Existing research notes." in text
        assert "outputs/overnight/job/assets" in text
        assert "returncode=0" in text
        assert text.count(module.night.BEGIN) == 1


def test_asset_failure_records_actual_code_without_claiming_success(finalizer, monkeypatch):
    module, run_dir = finalizer
    _state(run_dir, "failed_offline_jobs", error="ML failed", failed_stages=["ml"])
    calls = _mock_export(module, monkeypatch, returncode=7)
    assert module.check_once(run_dir) == "finalized"
    final = json.loads((run_dir / "status.json").read_text())
    assert final["status"] == "failed_assets"
    assert final["assets"]["previous_status"] == "failed_offline_jobs"
    assert final["assets"]["returncode"] == 7
    assert final["stages"][-1]["status"] == "failed"
    assert final["failed_stages"] == ["ml", "thesis_assets"]
    assert "ML failed" in final["error"]
    assert module.check_once(run_dir) == "already_finalized"
    assert len(calls) == 1


@pytest.mark.parametrize("status", ["running", "stopped", "completed_offline_jobs"])
def test_running_stop_and_running_stage_never_start_export(finalizer, monkeypatch, status):
    module, run_dir = finalizer
    state = _state(run_dir, status)
    if status == "completed_offline_jobs":
        state["stages"] = [{"name": "lora_data", "status": "running"}]
        (run_dir / "status.json").write_text(json.dumps(state))
    before = (run_dir / "status.json").read_bytes()
    calls = _mock_export(module, monkeypatch)
    assert module.check_once(run_dir) in {"waiting", "stopped"}
    assert not calls and (run_dir / "status.json").read_bytes() == before


def test_stop_file_prevents_any_downstream_stage(finalizer, monkeypatch):
    module, run_dir = finalizer
    _state(run_dir)
    stop = module.night.PROJECT_ROOT / "outputs/runs/STOP_FULL_EXTRACTION"
    stop.parent.mkdir(parents=True)
    stop.touch()
    calls = _mock_export(module, monkeypatch)
    assert module.check_once(run_dir) == "stopped"
    assert not calls


def test_stop_after_export_preserves_real_asset_code_and_marks_stopped(finalizer, monkeypatch):
    module, run_dir = finalizer
    _state(run_dir)
    calls = _mock_export(module, monkeypatch, stop_after=True)
    assert module.check_once(run_dir) == "stopped"
    final = json.loads((run_dir / "status.json").read_text())
    assert final["status"] == "stopped"
    assert final["assets"]["returncode"] == 0
    assert final["stages"][-1]["status"] == "completed"
    assert len(calls) == 1


def test_completed_export_is_recovered_without_repeating_after_finalizer_interruption(finalizer, monkeypatch):
    module, run_dir = finalizer
    _state(run_dir, "finalizing_assets", assets={
        "previous_status": "failed_offline_jobs", "status": "running",
        "out_dir": "outputs/overnight/job/assets", "manifest": "outputs/overnight/job/assets/manifest.json",
    }, stages=[{"name": "thesis_assets", "status": "completed", "returncode": 0,
                "log": "outputs/overnight/job/01_thesis_assets.log"}])
    (run_dir / "assets").mkdir()
    (run_dir / "assets/manifest.json").write_text('{"asset_count": 2}')
    calls = _mock_export(module, monkeypatch)
    assert module.check_once(run_dir) == "finalized"
    assert not calls
    final = json.loads((run_dir / "status.json").read_text())
    assert final["status"] == "failed_offline_jobs"
    assert final["assets"]["status"] == "completed"


def test_export_without_expected_manifest_cannot_claim_success(finalizer, monkeypatch):
    module, run_dir = finalizer
    _state(run_dir)
    monkeypatch.setattr(module.night.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=0))
    assert module.check_once(run_dir) == "finalized"
    final = json.loads((run_dir / "status.json").read_text())
    assert final["status"] == "failed_assets"
    assert final["assets"]["returncode"] == 0  # preserve actual process rc
    assert final["stages"][-1]["status"] == "invalid_output"
