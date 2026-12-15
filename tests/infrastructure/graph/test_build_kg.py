from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from backend.infrastructure.ingestion.corpus.registry import RegistryEntry
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    MaterialObservationRecord,
    MeasurementRecord,
)


@pytest.fixture
def script():
    spec = importlib.util.spec_from_file_location(
        "build_kg", Path(__file__).resolve().parents[3] / "scripts/build_kg.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _entry(pid: str, label: str = "cathode_research", **changes) -> RegistryEntry:
    return RegistryEntry(paper_id=pid, sha256=pid, file_name=f"{pid}.pdf",
                         parse_status="done", screen_label=label, **changes)


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def _run(root: Path, name: str, values: dict[str, float], *, version: str,
         finished: str | None = "2026-12-12T10:00:00", failed: tuple[str, ...] = (),
         failed_batches: int = 0, with_manifest: bool = True) -> Path:
    directory = root / name
    measurements = [{
        "paper_id": pid, "material_mention": "NVP", "formula": "Na3V2(PO4)3",
        "property": "specific_capacity", "value": value, "unit": "mAh/g",
        "grounding_status": "pass", "evidence_quote": f"delivers {value} mAh/g",
        "extraction_run_id": name,
    } for pid, value in values.items()]
    _write_jsonl(directory / "predictions.jsonl", measurements)
    _write_jsonl(directory / "materials.jsonl", [
        {"paper_id": pid, "mention": "NVP", "formula": "Na3V2(PO4)3"} for pid in values
    ])
    if with_manifest:
        (directory / "manifest.json").write_text(json.dumps({
            "postprocess_version": version, "finished_at": finished,
            "paper_ids": list(values), "failed_papers": [{"paper_id": pid} for pid in failed],
            "failed_batches": failed_batches, "measurements_kept": len(measurements),
        }))
    return directory


def test_selects_one_latest_successful_current_run_per_original_research_paper(script, tmp_path):
    registry = {
        "P1": _entry("P1"), "P2": _entry("P2"), "P3": _entry("P3", "review"),
        "P4": _entry("P4", "cathode_computational"), "P5": _entry("P5", duplicate_of="P1"),
    }
    current = script.POSTPROCESS_VERSION
    old = _run(tmp_path, "old", {"P1": 999}, version="old", finished="2026-12-12T23:00:00")
    good = _run(tmp_path, "good", {"P1": 100, "P2": 110}, version=current)
    new = _run(tmp_path, "new", {"P1": 120, "P2": 999, "P3": 999, "P4": 999, "P5": 999},
               version=current, finished="2026-12-12T11:00:00", failed=("P2",), failed_batches=1)
    partial = _run(tmp_path, "partial", {"P1": 999}, version=current, finished=None)
    untracked = _run(tmp_path, "untracked", {"P1": 999}, version=current,
                     finished="2026-12-12T12:00:00", failed_batches=1)
    selected, report = script.select_paper_runs([old, good, new, partial, untracked, new], registry)
    assert selected == {"P1": new.resolve(), "P2": good.resolve()}
    assert report["corpus_complete"]
    assert report["selected_papers"] == 2
    assert report["excluded_nonresearch_or_duplicate_paper_ids"] == ["P3", "P4", "P5"]
    assert {item["reason"] for item in report["skipped_runs"]} == {
        "postprocess_version_mismatch", "unfinished_manifest", "untracked_failed_batches",
    }


def test_legacy_input_requires_explicit_opt_in_and_never_overrides_current(script, tmp_path):
    registry = {"P1": _entry("P1")}
    legacy = _run(tmp_path, "legacy", {"P1": 999}, version="old", with_manifest=False)
    assert script.select_paper_runs([legacy], registry)[0] == {}
    selected, report = script.select_paper_runs([legacy], registry, allow_legacy=True)
    assert selected == {"P1": legacy.resolve()}
    assert not report["corpus_complete"]
    assert report["missing_complete_paper_ids"] == ["P1"]
    current = _run(tmp_path, "current", {"P1": 100}, version=script.POSTPROCESS_VERSION)
    assert script.select_paper_runs([legacy, current], registry, allow_legacy=True)[0] == {"P1": current.resolve()}


def test_main_imports_years_and_exports_only_selected_inputs(script, tmp_path, monkeypatch):
    root = tmp_path / "project"
    entries = [_entry("P1"), _entry("P2"), _entry("P3", "review")]
    _write_jsonl(root / "data/processed/corpus_registry.jsonl", [e.model_dump() for e in entries])
    _write_jsonl(root / "data/processed/publication_years.jsonl", [
        {"paper_id": "P1", "year": 2024}, {"paper_id": "P2", "year": None},
    ])
    old = _run(tmp_path, "old", {"P1": 100, "P2": 110}, version=script.POSTPROCESS_VERSION)
    new = _run(tmp_path, "new", {"P1": 120, "P3": 999}, version=script.POSTPROCESS_VERSION,
               finished="2026-12-12T12:00:00")
    monkeypatch.setattr(script, "PROJECT_ROOT", root)
    out_dir = tmp_path / "preview"
    export = tmp_path / "selected"
    assert script.main(["--run-dir", str(old), "--run-dir", str(new), "--version", "preview",
                        "--out-dir", str(out_dir), "--export-selected-run", str(export),
                        "--require-complete"]) == 0
    nodes = [json.loads(line) for line in (out_dir / "nodes.jsonl").read_text().splitlines()]
    publications = {n["_key"]: n for n in nodes if n["_label"] == "Publication"}
    assert publications["P1"]["year"] == 2024
    assert publications["P2"]["year"] is None
    assert "P3" not in publications
    assert {n["value"] for n in nodes if n["_label"] == "Measurement"} == {120, 110}
    selected_rows = [json.loads(line) for line in (export / "predictions.jsonl").read_text().splitlines()]
    assert {(r["paper_id"], r["value"]) for r in selected_rows} == {("P1", 120), ("P2", 110)}
    manifest = json.loads((export / "manifest.json").read_text())
    assert manifest["postprocess_version"] == script.POSTPROCESS_VERSION
    assert manifest["corpus_complete"] and manifest["paper_ids"] == ["P1", "P2"]
    assert manifest["paper_sources"]["P1"] == str(new.resolve())
    assert manifest["measurements_kept"] == 2


def test_require_complete_refuses_missing_papers_without_writing_graph(script, tmp_path, monkeypatch):
    root = tmp_path / "project"
    _write_jsonl(root / "data/processed/corpus_registry.jsonl", [_entry("P1").model_dump(), _entry("P2").model_dump()])
    run = _run(tmp_path, "run", {"P1": 100}, version=script.POSTPROCESS_VERSION)
    monkeypatch.setattr(script, "PROJECT_ROOT", root)
    out_dir = tmp_path / "final"
    assert script.main(["--run-dir", str(run), "--out-dir", str(out_dir), "--require-complete"]) == 1
    assert not out_dir.exists()


def test_selected_export_deduplicates_exact_rows_and_preserves_failed_values_for_ablation(script, tmp_path):
    good = MeasurementRecord(paper_id="P1", material_mention="NVP", property="specific_capacity",
                             value=100, unit="mAh/g", grounding_status="pass")
    partial = good.model_copy(update={"value": 95, "grounding_status": "partial"})
    implausible = good.model_copy(update={"value": 9999, "plausibility": "implausible"})
    selection = {"postprocess_version": script.POSTPROCESS_VERSION,
                 "legacy_selected_paper_ids": [], "paper_sources": {"P1": "/runs/current"},
                 "corpus_complete": False, "allow_legacy_runs": False}
    script.export_selected_run(tmp_path, [], [good, good, partial, implausible], selection)
    all_rows = [json.loads(line) for line in (tmp_path / "predictions.jsonl").read_text().splitlines()]
    grounded = [json.loads(line) for line in (tmp_path / "predictions_grounded.jsonl").read_text().splitlines()]
    assert {r["value"] for r in all_rows} == {100, 95, 9999}
    assert len(all_rows) == 3 and [r["value"] for r in grounded] == [100]


def test_default_formal_version_refuses_partial_coverage_even_without_explicit_gate(script, tmp_path, monkeypatch):
    root = tmp_path / "project"
    _write_jsonl(root / "data/processed/corpus_registry.jsonl", [_entry("P1").model_dump(), _entry("P2").model_dump()])
    run = _run(tmp_path, "run", {"P1": 100}, version=script.POSTPROCESS_VERSION)
    monkeypatch.setattr(script, "PROJECT_ROOT", root)
    assert script.main(["--run-dir", str(run)]) == 1
    assert not (root / "data/kg/v2.0").exists()
    assert script.main(["--run-dir", str(run), "--version", "v2.0-preview-test"]) == 0


def test_manifest_failure_ids_outside_attempted_papers_invalidate_run(script, tmp_path):
    run = _run(tmp_path, "bad", {"P1": 100}, version=script.POSTPROCESS_VERSION,
               failed=("P999",), failed_batches=1)
    selected, report = script.select_paper_runs([run], {"P1": _entry("P1")})
    assert selected == {}
    assert report["skipped_runs"][0]["reason"] == "failed_papers_outside_manifest"


def test_r4b_flag_builds_isolated_offline_observation_graph(script, tmp_path, monkeypatch):
    root = tmp_path / "project"
    _write_jsonl(root / "data/processed/corpus_registry.jsonl", [_entry("P1").model_dump()])
    run = _run(tmp_path, "run", {"P1": 100}, version=script.POSTPROCESS_VERSION)
    materials = [json.loads(line) for line in (run / "materials.jsonl").read_text().splitlines()]
    materials[0]["dopants"] = "Mg"
    _write_jsonl(run / "materials.jsonl", materials)
    sample_key = script._legacy_material_observation(
        script.MaterialRecord.model_validate(materials[0])
    ).sample_key
    observation = MaterialObservationRecord(
        observation_id="obs-1", paper_id="P1", sample_key=sample_key, mention="NVP",
        formula="Na3V2(PO4)3", proposed_dopants=["Mg"], evidence_quote="NVP was Mg modified.",
        source_match_status="unique_exact", source_chunk_id="chunk-1", source_modality="text",
            candidate_chunk_ids=["chunk-1"], input_chunk_ids=["chunk-1"],
        claim_status="candidate_only", dopant_support_status="not_assessed",
    )
    _write_jsonl(run / "material_observations.jsonl", [observation.model_dump(mode="json")])
    _write_jsonl(run / "control_observations.jsonl", [])
    monkeypatch.setattr(script, "PROJECT_ROOT", root)
    out_dir = tmp_path / "r4b-graph"

    assert script.main(["--run-dir", str(run), "--r4b-provenance", "--out-dir", str(out_dir)]) == 0
    nodes = [json.loads(line) for line in (out_dir / "nodes.jsonl").read_text().splitlines()]
    edges = [json.loads(line) for line in (out_dir / "edges.jsonl").read_text().splitlines()]
    assert any(row.get("_label") == "MaterialObservation" for row in nodes)
    assert any(row["relation"] == "PROPOSED_DOPANT" for row in edges)
    assert not any(row["relation"] == "DOPED_WITH" for row in edges)
    report = json.loads((out_dir / "kg_stats.json").read_text())
    assert report["version"] == "v2.1-r4b-provenance"
    assert report["ontology"] == "kg-r4b-v2.1"
    assert report["r4b_provenance"] is True
    assert report["recommendation_ready"] is False


def test_r4b_graph_refuses_neo4j_load(script):
    with pytest.raises(SystemExit) as raised:
        script.main(["--run-dir", "/missing", "--r4b-provenance", "--neo4j"])
    assert raised.value.code == 2
