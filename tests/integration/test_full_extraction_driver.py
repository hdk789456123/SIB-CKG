from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


def _script(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[2] / "scripts/run_full_extraction.py"
    spec = importlib.util.spec_from_file_location("full_extraction_driver", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(module, "DONE_LOG", tmp_path / "rounds.jsonl")
    monkeypatch.setattr(module, "STOP_FILE", tmp_path / "STOP")
    monkeypatch.setattr(module.os, "environ", {})
    return module


def _manifest(root: Path, name: str, **data) -> None:
    path = root / name / "manifest.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"finished_at": "2026-12-13T02:00:00", **data}))
    for filename in ("predictions.jsonl", "predictions_grounded.jsonl", "materials.jsonl"):
        (path.parent / filename).write_text("")


def test_only_original_research_is_selected_by_default(tmp_path, monkeypatch):
    script = _script(tmp_path, monkeypatch)
    registry = tmp_path / "registry.jsonl"
    labels = ["cathode_research", "review", "cathode_computational", "off_topic"]
    rows = [dict(paper_id=f"P{i}", parse_status="done", screen_label=label) for i, label in enumerate(labels)]
    registry.write_text("\n".join(json.dumps(row) for row in rows))
    monkeypatch.setattr(script, "REGISTRY", registry)
    assert script._primary_done_papers(set()) == ["P0"]


def test_legacy_or_partial_runs_do_not_count_as_complete(tmp_path, monkeypatch):
    script = _script(tmp_path, monkeypatch)
    monkeypatch.setattr(script, "RUNS_DIR", tmp_path)
    _manifest(tmp_path, "01_full_corpus", paper_ids=["old"], cost_cny=1)
    _manifest(tmp_path, "02_full_corpus", postprocess_version="r2_integrity_v1",
              paper_ids=["ok", "partial"], failed_papers=[{"paper_id": "partial"}], failed_batches=1)
    assert script._already_extracted() == {"ok"}


def test_inconsistent_failure_ids_do_not_certify_completeness(tmp_path, monkeypatch):
    script = _script(tmp_path, monkeypatch)
    monkeypatch.setattr(script, "RUNS_DIR", tmp_path)
    _manifest(tmp_path, "01_full_corpus", postprocess_version="r2_integrity_v1",
              paper_ids=["actual"], failed_papers=[{"paper_id": "unrelated"}], failed_batches=1)
    assert script._already_extracted() == set()


def test_cost_is_counted_once_per_manifest_not_round_log(tmp_path, monkeypatch):
    script = _script(tmp_path, monkeypatch)
    monkeypatch.setattr(script, "RUNS_DIR", tmp_path)
    _manifest(tmp_path, "01_full_corpus", cost_cny=1.2)
    _manifest(tmp_path, "02_full_corpus", cost_cny=2.3)
    assert script._recorded_cost() == 3.5


def test_budget_stops_before_another_subprocess(tmp_path, monkeypatch):
    script = _script(tmp_path, monkeypatch)
    monkeypatch.setattr(script, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(script, "_primary_done_papers", lambda _: ["P1"])
    _manifest(tmp_path, "01_full_corpus", cost_cny=5)
    assert script.main(["--max-cost-cny", "4"]) == 3


def test_remaining_json_uses_same_completion_policy(tmp_path, monkeypatch, capsys):
    script = _script(tmp_path, monkeypatch)
    monkeypatch.setattr(script, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(script, "_primary_done_papers", lambda _: ["P1", "P2"])
    _manifest(tmp_path, "01_full_corpus", postprocess_version="r2_integrity_v1", paper_ids=["P1"])
    assert script.main(["--status-json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["candidates"] == 2
    assert status["complete"] == 1
    assert status["remaining"] == 1


def test_successful_run_takes_priority_over_another_partial_attempt(tmp_path, monkeypatch):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"], failed_papers=[], failed_batches=0)
    _manifest(tmp_path, "02_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"], failed_papers=[{"paper_id": "P1"}], failed_batches=1)
    assert script._already_extracted() == {"P1"}


@pytest.mark.parametrize("finished_at", [None, "", "not-a-date", [], 1])
def test_unfinished_or_invalid_finished_manifest_never_certifies_complete(tmp_path, monkeypatch, finished_at):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"], finished_at=finished_at)
    assert script._already_extracted() == set()


@pytest.mark.parametrize("missing", ["predictions.jsonl", "predictions_grounded.jsonl", "materials.jsonl"])
def test_all_expected_output_files_are_required_for_completion(tmp_path, monkeypatch, missing):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION, paper_ids=["P1"])
    (tmp_path / "01_full_corpus" / missing).unlink()
    assert script._already_extracted() == set()


@pytest.mark.parametrize(("count_field", "filename"), [
    ("measurements_kept", "predictions.jsonl"),
    ("measurements_grounded", "predictions_grounded.jsonl"),
    ("materials", "materials.jsonl"),
])
def test_recorded_output_count_must_match_file(tmp_path, monkeypatch, count_field, filename):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"], **{count_field: 2})
    (tmp_path / "01_full_corpus" / filename).write_text('{"paper_id":"P1"}\n')
    assert script._already_extracted() == set()


@pytest.mark.parametrize("line", ["{broken", "[]", '"string"', "7", "null"])
def test_malformed_or_non_object_output_row_never_certifies_complete(tmp_path, monkeypatch, line):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"], measurements_kept=1)
    (tmp_path / "01_full_corpus" / "predictions.jsonl").write_text(line + "\n")
    assert script._already_extracted() == set()


@pytest.mark.parametrize("output_papers", [["outside"], ["P1", "outside"]])
def test_output_records_must_belong_to_manifest_papers(tmp_path, monkeypatch, output_papers):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"], measurements_kept=len(output_papers))
    rows = "".join(json.dumps({"paper_id": paper}) + "\n" for paper in output_papers)
    (tmp_path / "01_full_corpus" / "predictions.jsonl").write_text(rows)
    assert script._already_extracted() == set()


def test_empty_output_file_is_complete_only_when_manifest_records_zero(tmp_path, monkeypatch):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"], measurements_kept=0)
    assert script._already_extracted() == {"P1"}


def test_legacy_manifest_without_counts_still_requires_valid_member_rows(tmp_path, monkeypatch):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"])
    (tmp_path / "01_full_corpus" / "predictions.jsonl").write_text("{broken}\n")
    assert script._already_extracted() == set()


@pytest.mark.parametrize("invalid_count", [-1, True, "1", None])
def test_invalid_recorded_output_count_never_certifies_complete(tmp_path, monkeypatch, invalid_count):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"], measurements_kept=invalid_count)
    assert script._already_extracted() == set()


def test_valid_zero_and_nonzero_counts_preserve_completed_papers(tmp_path, monkeypatch):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["empty"], measurements_kept=0, measurements_grounded=0, materials=0)
    _manifest(tmp_path, "02_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"], measurements_kept=1, measurements_grounded=1, materials=1)
    for filename in ("predictions.jsonl", "predictions_grounded.jsonl", "materials.jsonl"):
        (tmp_path / "02_full_corpus" / filename).write_text('\n{"paper_id":"P1"}\n\n')
    assert script._already_extracted() == {"empty", "P1"}


@pytest.mark.parametrize("payload", [[], ["not", "an", "object"], None, "string", 7])
def test_non_object_json_manifests_are_ignored_by_all_progress_readers(tmp_path, monkeypatch, payload):
    script = _script(tmp_path, monkeypatch)
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["P1"], cost_cny=0.2)
    broken = tmp_path / "02_full_corpus" / "manifest.json"
    broken.parent.mkdir()
    broken.write_text(json.dumps(payload))
    assert len(script._manifests()) == 1
    assert script._already_extracted() == {"P1"}
    assert script._failed_attempts() == {}
    assert script._recorded_cost() == 0.2


def test_unfinished_missing_outputs_do_not_inflate_status_complete_count(tmp_path, monkeypatch, capsys):
    script = _script(tmp_path, monkeypatch)
    monkeypatch.setattr(script, "_primary_done_papers", lambda _: ["complete", "incomplete"])
    _manifest(tmp_path, "01_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["complete"], measurements_kept=0)
    _manifest(tmp_path, "02_full_corpus", postprocess_version=script.POSTPROCESS_VERSION,
              paper_ids=["incomplete"], finished_at=None)
    assert script.main(["--status-json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["complete"] == 1
    assert status["remaining"] == 1


@pytest.mark.parametrize("missing_manifest", [False, True])
def test_failed_front_paper_is_isolated_and_other_papers_still_finish(
    tmp_path, monkeypatch, missing_manifest
):
    script = _script(tmp_path, monkeypatch)
    monkeypatch.setattr(script, "_primary_done_papers", lambda _: ["bad", "good"])
    calls = []

    def run(command, **kwargs):
        paper = command[command.index("--paper") + 1]
        calls.append(paper)
        if missing_manifest and paper == "bad":
            raise script.subprocess.TimeoutExpired(command, kwargs["timeout"])
        run_name = command[command.index("--run-name") + 1]
        _manifest(
            tmp_path, f"{len(calls):02d}_{run_name}",
            postprocess_version=script.POSTPROCESS_VERSION,
            paper_ids=[paper],
            failed_papers=[{"paper_id": paper}] if paper == "bad" else [],
            failed_batches=1 if paper == "bad" else 0,
        )
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(script.subprocess, "run", run)
    assert script.main(["--per-round", "1"]) == 4
    assert calls.count("bad") == 3
    assert calls.count("good") == 1
    assert script._already_extracted() == {"good"}
    assert script._failed_attempts()["bad"] == 3


@pytest.mark.parametrize("argument", ["--per-round", "--concurrency", "--max-paper-attempts", "--round-timeout-s"])
def test_zero_safety_parameters_are_rejected_before_running_a_child(tmp_path, monkeypatch, argument):
    script = _script(tmp_path, monkeypatch)
    monkeypatch.setattr(script, "_primary_done_papers", lambda _: ["P1"])

    def run(*args, **kwargs):
        pytest.fail("invalid safety parameters must not start extraction")

    monkeypatch.setattr(script.subprocess, "run", run)
    with pytest.raises(SystemExit) as raised:
        script.main([argument, "0"])
    assert raised.value.code == 2


@pytest.mark.parametrize(
    ("driver_rc", "remaining", "expected_rc", "expected_calls"),
    [(2, 1, 2, 3), (0, 1, 2, 3), (3, 1, 3, 1), (4, 1, 4, 1), (5, 1, 5, 1), (0, 0, 0, 1)],
)
def test_supervisor_stops_on_budget_isolation_stop_or_three_failed_runs(
    tmp_path, driver_rc, remaining, expected_rc, expected_calls
):
    # Run the wrapper in a separate temporary project containing only this fake driver.
    # No real extraction script, corpus, credentials or response cache is accessible.
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    supervisor = scripts / "supervise_extraction.sh"
    shutil.copyfile(Path(__file__).resolve().parents[2] / "scripts/supervise_extraction.sh", supervisor)
    (scripts / "run_full_extraction.py").write_text(
        "import json, os, sys\nfrom pathlib import Path\n"
        "if '--status-json' in sys.argv:\n"
        "    print(json.dumps({'remaining': int(os.environ['FAKE_REMAINING'])}))\n"
        "else:\n"
        "    with Path('driver_calls').open('a') as handle: handle.write('called\\n')\n"
        "    sys.exit(int(os.environ['FAKE_RC']))\n"
    )
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    sleep = binary_dir / "sleep"
    sleep.write_text("#!/bin/sh\nexit 0\n")
    sleep.chmod(0o755)
    env = {
        "PATH": str(binary_dir) + os.pathsep + "/usr/bin:/bin",
        "PYTHON": sys.executable,
        "LOG": str(tmp_path / "supervisor.log"),
        "FAKE_RC": str(driver_rc),
        "FAKE_REMAINING": str(remaining),
    }
    result = subprocess.run(["/bin/bash", str(supervisor)], env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode == expected_rc, result.stderr
    assert len((tmp_path / "driver_calls").read_text().splitlines()) == expected_calls
    assert not (tmp_path / "outputs/runs/.full_extraction_supervisor.lock").exists()
