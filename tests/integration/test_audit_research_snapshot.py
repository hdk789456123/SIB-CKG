from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from scripts import audit_research_snapshot as audit
from tests.integration.test_audit_lora_data import exported  # noqa: F401


def _json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _rows(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _fixture(root: Path) -> Path:
    run = root / "outputs/overnight/run"
    selected = run / "selected_run"
    _json(run / "status.json", {
        "status": "completed_offline_jobs", "graph_version": "v2.0", "stages": [],
        "finished_at": "2026-12-13T05:00:00+08:00", "assets": {"finalized_at": "now"},
    })
    _rows(root / "data/processed/corpus_registry.jsonl", [
        {"paper_id": "P1", "parse_status": "done", "screen_label": "cathode_research"},
        {"paper_id": "P2", "parse_status": "done", "screen_label": "review"},
    ])
    _json(selected / "manifest.json", {
        "postprocess_version": audit.POSTPROCESS_VERSION, "paper_ids": ["P1"],
        "paper_sources": {"P1": str(root / "source")}, "corpus_complete": True,
        "measurements_kept": 1, "measurements_grounded": 1,
    })
    record = {"paper_id": "P1", "value": 100.0, "property": "specific_capacity", "unit": "mAh/g",
              "c_rate": 1.0, "grounding_status": "pass", "plausibility": None}
    _rows(selected / "predictions.jsonl", [record])
    _rows(selected / "predictions_grounded.jsonl", [record])
    _rows(selected / "materials.jsonl", [{"paper_id": "P1"}])
    graph = root / "data/kg/v2.0"
    _rows(graph / "nodes.jsonl", [
        {"id": "m", "_label": "Material", "canonical": "Na3O12P3V2"},
        {"id": "x", "_label": "Measurement", "paper_id": "P1"},
        {"id": "e", "_label": "Evidence"},
        {"id": "p", "_label": "Publication", "_key": "P1"},
    ])
    _rows(graph / "edges.jsonl", [
        {"source": "m", "target": "x", "relation": "HAS_MEASUREMENT"},
        {"source": "x", "target": "e", "relation": "SUPPORTED_BY", "quote": "capacity 100 mAh/g"},
        {"source": "e", "target": "p", "relation": "FROM"},
    ])
    _json(graph / "kg_stats.json", {"statistics": {"nodes": 4, "edges": 3}})
    return run


def test_snapshot_audit_checks_sources_and_preserves_inputs(tmp_path):
    run = _fixture(tmp_path)
    inputs = {path: audit.sha256(path) for path in tmp_path.rglob("*") if path.is_file()}
    result = audit.audit_snapshot(run, tmp_path)
    assert result["technical_checks_passed"] is False
    assert result["checks"]["r7_source_audit_passed"] is False
    assert result["quality_certified"] is False
    assert result["acceptance"]["r2_full_corpus"] is True
    assert result["acceptance"]["r2_at_least_10000_conditioned_records"] is False
    assert result["extraction"]["with_any_condition"] == 1
    assert result["graph"]["bad_source_chain_ids"] == []
    assert all(audit.sha256(path) == digest for path, digest in inputs.items())


def test_missing_paper_or_broken_evidence_cannot_pass(tmp_path):
    run = _fixture(tmp_path)
    path = tmp_path / "data/processed/corpus_registry.jsonl"
    rows = audit.read_rows(path)
    rows.append({"paper_id": "P3", "parse_status": "done", "screen_label": "cathode_research"})
    _rows(path, rows)
    _rows(tmp_path / "data/kg/v2.0/edges.jsonl", [])
    result = audit.audit_snapshot(run, tmp_path)
    assert not result["technical_checks_passed"]
    assert not result["checks"]["complete_corpus"]
    assert result["extraction"]["missing_paper_ids"] == ["P3"]
    assert result["graph"]["bad_source_chain_ids"] == ["x"]


def test_source_changes_or_training_paper_overlap_are_reported(tmp_path):
    run = _fixture(tmp_path)
    source = run / "selected_run"
    _json(run / "ml/model_card.json", {
        "sources": [{"run_dir": str(source), "sha256": {"predictions.jsonl": "changed"}}],
        "validation": {"folds": [{"train_papers": ["P1"], "test_papers": ["P1"]}]},
    })
    result = audit.audit_snapshot(run, tmp_path)
    assert not result["checks"]["ml:source_hashes"]
    assert not result["checks"]["ml:paper_disjoint"]


def test_wait_does_not_audit_active_or_stopped_jobs(tmp_path, monkeypatch):
    run = _fixture(tmp_path)
    monkeypatch.setattr(audit, "PROJECT_ROOT", tmp_path)
    state = audit.read_json(run / "status.json")
    state["status"] = "running"
    _json(run / "status.json", state)
    assert audit.main(["--run-dir", str(run)]) == 3
    state["status"] = "stopped"
    _json(run / "status.json", state)
    assert audit.main(["--run-dir", str(run)]) == 5
    assert not (run / "audit_final").exists()


def test_wait_requires_asset_finalization_and_no_active_stages():
    state = {"status": "completed_offline_jobs", "finished_at": "now", "stages": []}
    assert not audit.ready(state)
    state["assets"] = {"finalized_at": "now"}
    assert audit.ready(state)
    state["stages"] = [{"status": "running"}]
    assert not audit.ready(state)


@pytest.fixture
def r7_run(tmp_path, exported):  # noqa: F811
    data, cache, registry, gold = exported
    root = tmp_path / "project"
    run = _fixture(root)
    registry_out, gold_out = root / "data/processed/corpus_registry.jsonl", root / "data/gold/papers.csv"
    gold_out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(registry, registry_out)
    shutil.copyfile(gold, gold_out)
    candidate = run / "lora_data"
    shutil.copytree(data, candidate)
    manifest_path = candidate / "file_manifest.json"
    manifest = audit.read_json(manifest_path)
    original_snapshot = Path(manifest["source_inputs"]["input_snapshot"]["path"])
    snapshot_rows = audit.read_rows(original_snapshot)
    for row in snapshot_rows:
        original = Path(row["source_manifest"])
        new = root / "sources" / row["paper_id"] / "manifest.json"
        new.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, new)
        row["source_manifest"] = str(new)
        row["source_manifest_sha256"] = audit.sha256(new)
    _rows(original_snapshot, snapshot_rows)
    shutil.copyfile(original_snapshot, candidate / "input_snapshot.jsonl")
    snapshot_sha = audit.sha256(original_snapshot)
    manifest["source_inputs"]["input_snapshot"]["sha256"] = snapshot_sha
    manifest["source_config"]["input_snapshot_sha256"] = snapshot_sha
    from scripts.audit_lora_data import canonical, sha
    config_sha = sha(canonical(manifest["source_config"]))
    manifest["source_config_sha256"] = config_sha
    for name in ("data_summary.json", "split_manifest.json"):
        payload = audit.read_json(candidate / name)
        payload.update(input_snapshot_sha256=snapshot_sha, source_config_sha256=config_sha)
        _json(candidate / name, payload)
    for name, binding in manifest["files"].items():
        binding["sha256"] = audit.sha256(candidate / name)
    for key, path in (("registry", registry_out), ("gold_papers", gold_out)):
        manifest["source_inputs"][key] = {"path": str(path), "sha256": audit.sha256(path)}
    _json(manifest_path, manifest)
    from scripts.audit_lora_data import audit_sft
    stored = audit_sft(candidate, cache, registry_out, gold_out)
    assert stored["technical_pass"], stored
    report_path = run / "lora_source_audit/audit.json"
    _json(report_path, stored)
    snapshot = Path(manifest["source_inputs"]["input_snapshot"]["path"])
    rows = audit.read_rows(snapshot)
    selected = audit.read_json(run / "selected_run/manifest.json")
    selected.update(model="teacher", prompt_version="extract_v2")
    selected["paper_ids"] = [row["paper_id"] for row in rows]
    selected["paper_sources"] = {row["paper_id"]: str(Path(row["source_manifest"]).parent) for row in rows}
    _json(run / "selected_run/manifest.json", selected)
    for name in ("predictions.jsonl", "predictions_grounded.jsonl"):
        records = audit.read_rows(run / "selected_run" / name)
        records[0]["paper_id"] = "paper-train"
        _rows(run / "selected_run" / name, records)
    graph = root / "data/kg/v2.0/nodes.jsonl"
    nodes = audit.read_rows(graph)
    nodes[1]["paper_id"], nodes[3]["_key"] = "paper-train", "paper-train"
    _rows(graph, nodes)
    state = audit.read_json(run / "status.json")
    state["stages"] = [{"name": name, "status": "completed", "returncode": 0}
                       for name in ("lora_data", "lora_source_audit")]
    state["r7"] = {"input_snapshot": str(snapshot), "input_snapshot_sha256": audit.sha256(snapshot),
                   "model": "teacher", "prompt_version": "extract_v2", "source_audit_passed": True,
                   "technical_checks_passed": True, "artifact_status": "candidate_only",
                   "quality_certified": False, "training_authorized": False,
                   "audit_path": str(report_path), "audit_sha256": audit.sha256(report_path),
                   "file_manifest_path": str(manifest_path), "file_manifest_sha256": audit.sha256(manifest_path)}
    _json(run / "status.json", state)
    return root, run, state


def test_current_audit_requires_live_r7_replay_and_keeps_unapproved_status(r7_run):
    root, run, state = r7_run
    result = audit.audit_snapshot(run, root)
    assert result["schema_version"] == "research_snapshot_audit_v2"
    assert result["technical_checks_passed"], result
    assert result["acceptance"]["r7_source_audit_passed"] is True
    assert result["acceptance"]["r7_candidate_quality_certified"] is False
    assert result["r7"]["live_audit"]["technical_pass"] is True
    assert result["r7"]["training_authorized"] is False
    assert state == audit.read_json(run / "status.json")


@pytest.mark.parametrize("field,value", [("quality_certified", True), ("training_authorized", True),
                                        ("source_audit_passed", False), ("audit_sha256", "wrong"),
                                        ("input_snapshot_sha256", "wrong"), ("model", "other")])
def test_current_r7_audit_refuses_tampered_state(r7_run, field, value):
    root, run, state = r7_run
    state["r7"][field] = value
    assert not audit.audit_r7_source(run, root, state)["source_audit_passed"]


@pytest.mark.parametrize("field,value", [("quality_certified", True), ("technical_pass", False),
                                        ("technical_checks_passed", False), ("errors_n", False),
                                        ("api_calls", False), ("checks", 0), ("counts", {})])
def test_rehashed_saved_report_cannot_bypass_live_gate(r7_run, field, value):
    root, run, state = r7_run
    report_path = Path(state["r7"]["audit_path"])
    report = audit.read_json(report_path)
    report[field] = value
    _json(report_path, report)
    state["r7"]["audit_sha256"] = audit.sha256(report_path)
    assert not audit.audit_r7_source(run, root, state)["source_audit_passed"]


def test_report_with_source_changed_after_audit_fails(r7_run):
    root, run, state = r7_run
    snapshot = audit.read_rows(Path(state["r7"]["input_snapshot"]))
    Path(snapshot[0]["markdown_path"]).write_text("changed after successful stored audit")
    result = audit.audit_r7_source(run, root, state)
    assert not result["source_audit_passed"]
    assert not result["checks"]["live_source_audit"]


def test_selected_graph_and_r7_must_have_same_source_manifests(r7_run):
    root, run, state = r7_run
    selected_path = run / "selected_run/manifest.json"
    selected = audit.read_json(selected_path)
    selected["paper_sources"]["paper-train"] = str(root / "different-source")
    _json(selected_path, selected)
    result = audit.audit_r7_source(run, root, state)
    assert not result["source_audit_passed"]
    assert not result["checks"]["selected_source_alignment"]


def test_duplicate_or_missing_r7_stage_cannot_complete(r7_run):
    root, run, state = r7_run
    state["stages"].append(dict(state["stages"][0]))
    assert not audit.audit_r7_source(run, root, state)["source_audit_passed"]
    state["stages"] = []
    assert not audit.audit_r7_source(run, root, state)["source_audit_passed"]


def test_legacy_saved_success_is_preserved_without_current_certification(tmp_path, monkeypatch):
    run = _fixture(tmp_path)
    old = {"technical_checks_passed": True}
    _json(run / "audit_final/audit.json", old)
    monkeypatch.setattr(audit, "PROJECT_ROOT", tmp_path)
    assert audit.main(["--run-dir", str(run)]) == 2
    assert audit.read_json(run / "audit_final/audit.json") == old


def test_new_output_can_reaudit_historical_run_without_overwriting_old(tmp_path, monkeypatch):
    run = _fixture(tmp_path)
    old = {"technical_checks_passed": True}
    _json(run / "audit_final/audit.json", old)
    monkeypatch.setattr(audit, "PROJECT_ROOT", tmp_path)
    out = tmp_path / "outputs/audit/new-protocol"
    assert audit.main(["--run-dir", str(run), "--out-dir", str(out)]) == 2
    assert audit.read_json(run / "audit_final/audit.json") == old
    assert audit.read_json(out / "audit.json")["schema_version"] == "research_snapshot_audit_v2"
    assert not audit.read_json(out / "audit.json")["checks"]["r7_source_audit_passed"]


def test_same_directory_different_manifest_is_rejected(r7_run):
    root, run, state = r7_run
    path = run / "selected_run/manifest.json"
    selected = audit.read_json(path)
    # Preserve the directory but make the actual chosen manifest another teacher.
    selected.update(model="other", prompt_version="other")
    origin = Path(selected["paper_sources"]["paper-train"]) / "manifest.json"
    alternate = origin.with_name("alternate-manifest.json")
    shutil.copyfile(origin, alternate)
    payload = audit.read_json(origin)
    payload.update(model="other", prompt_version="other")
    _json(origin, payload)
    _json(path, selected)
    assert not audit.audit_r7_source(run, root, state)["source_audit_passed"]


@pytest.mark.parametrize("field,value", [("run_dir", "different-run"), ("input_sha256", {"different": "scope"})])
def test_cached_v2_report_must_match_current_full_scope(r7_run, monkeypatch, field, value):
    root, run, state = r7_run
    previous = audit.audit_snapshot(run, root)
    assert previous["technical_checks_passed"]
    previous[field] = value
    _json(run / "audit_final/audit.json", previous)
    monkeypatch.setattr(audit, "PROJECT_ROOT", root)
    assert audit.main(["--run-dir", str(run)]) == 2
    assert audit.read_json(run / "audit_final/audit.json")[field] == value


def test_identical_manifest_in_same_directory_does_not_match_selected_file(r7_run):
    root, run, state = r7_run
    from scripts.audit_lora_data import audit_sft, canonical, sha
    data = run / "lora_data"
    manifest_path = data / "file_manifest.json"
    manifest = audit.read_json(manifest_path)
    snapshot_path = Path(state["r7"]["input_snapshot"])
    rows = audit.read_rows(snapshot_path)
    origin = Path(rows[0]["source_manifest"])
    alternate = origin.with_name("alternate.json")
    shutil.copyfile(origin, alternate)
    rows[0]["source_manifest"] = str(alternate)
    _rows(snapshot_path, rows)
    shutil.copyfile(snapshot_path, data / "input_snapshot.jsonl")
    digest = audit.sha256(snapshot_path)
    manifest["source_inputs"]["input_snapshot"]["sha256"] = digest
    manifest["source_config"]["input_snapshot_sha256"] = digest
    config_sha = sha(canonical(manifest["source_config"]))
    manifest["source_config_sha256"] = config_sha
    for name in ("data_summary.json", "split_manifest.json"):
        payload = audit.read_json(data / name)
        payload.update(input_snapshot_sha256=digest, source_config_sha256=config_sha)
        _json(data / name, payload)
    for name, binding in manifest["files"].items():
        binding["sha256"] = audit.sha256(data / name)
    _json(manifest_path, manifest)
    cache = Path(manifest["source_config"]["cache_path"])
    report = audit_sft(data, cache, root / "data/processed/corpus_registry.jsonl", root / "data/gold/papers.csv")
    assert report["technical_pass"], report
    audit_path = Path(state["r7"]["audit_path"])
    _json(audit_path, report)
    state["r7"].update(input_snapshot_sha256=digest, file_manifest_sha256=audit.sha256(manifest_path),
                       audit_sha256=audit.sha256(audit_path))
    result = audit.audit_r7_source(run, root, state)
    assert not result["source_audit_passed"]
    assert result["checks"]["live_source_audit"] is True
    assert result["checks"]["selected_source_alignment"] is False


def test_cached_current_report_requires_and_accepts_unchanged_scope(r7_run, monkeypatch):
    root, run, state = r7_run
    previous = audit.audit_snapshot(run, root)
    assert previous["technical_checks_passed"]
    path = run / "audit_final/audit.json"
    _json(path, previous)
    before = path.read_bytes()
    monkeypatch.setattr(audit, "PROJECT_ROOT", root)
    assert audit.main(["--run-dir", str(run)]) == 0
    assert path.read_bytes() == before


def test_explicit_selected_snapshot_state_hash_is_enforced(r7_run):
    root, run, state = r7_run
    state["r7"].update(selected_manifest_path=str(run / "selected_run/manifest.json"),
                       selected_manifest_sha256="wrong")
    result = audit.audit_r7_source(run, root, state)
    assert not result["source_audit_passed"]
    assert not result["checks"]["selected_manifest_state_binding"]
