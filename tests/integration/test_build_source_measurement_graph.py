from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.build_source_measurement_graph import build_source_graph


def write(path: Path, value):
    path.write_text("".join(json.dumps(row) + "\n" for row in value))


def setup(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    records = [
        {
            "paper_id": "P1",
            "material_mention": "A",
            "formula": "NaMnO2",
            "property": "specific_capacity",
            "value": 150,
            "unit": "mAh/g",
            "grounding_status": "pass",
            "evidence_quote": "A has 150 mAh/g",
            "chunk_id": "abc",
            "plausibility": "",
        },
        {
            "paper_id": "P1",
            "material_mention": "B",
            "formula": "NaMnO2",
            "property": "specific_capacity",
            "value": 150,
            "unit": "mAh/g",
            "grounding_status": "pass",
            "evidence_quote": "B has 150 mAh/g",
            "chunk_id": "abc",
            "plausibility": "",
        },
        {
            "paper_id": "P1",
            "material_mention": "A",
            "property": "specific_capacity",
            "value": 180,
            "unit": "mAh/g",
            "grounding_status": "fail",
            "evidence_quote": "missing",
        },
    ]
    write(source / "predictions.jsonl", records)
    write(
        source / "materials.jsonl",
        [
            {"paper_id": "P1", "mention": "A", "formula": "NaMnO2"},
            {"paper_id": "P1", "mention": "B", "formula": "NaMnO2"},
        ],
    )
    (source / "manifest.json").write_text(
        json.dumps(
            {
                "stage": "R3-selected-input",
                "postprocess_version": "r2_integrity_v1",
                "corpus_complete": True,
                "allow_legacy_runs": False,
                "paper_ids": ["P1"],
                "papers": 1,
                "measurements_kept": 3,
                "measurements_grounded": 2,
                "materials": 2,
                "failed_papers": [],
                "failed_batches": 0,
            }
        )
    )
    registry = tmp_path / "registry.jsonl"
    write(
        registry,
        [
            {
                "paper_id": "P1",
                "title": "Title",
                "doi": "10.test/one",
                "year": 2025,
                "parse_status": "done",
                "screen_label": "cathode_research",
                "duplicate_of": None,
            }
        ],
    )
    hashes = {
        name: hashlib.sha256((source / name).read_bytes()).hexdigest()
        for name in ("predictions.jsonl", "materials.jsonl", "manifest.json")
    }
    hashes["registry"] = hashlib.sha256(registry.read_bytes()).hexdigest()
    return source, registry, hashes


def test_builds_source_bound_graph_without_touching_inputs(tmp_path):
    source, registry, hashes = setup(tmp_path)
    before = {path: path.read_bytes() for path in source.iterdir()}
    out = tmp_path / "graph"
    report = build_source_graph(
        source, registry, hashes, out, graph_version="candidate", expected_papers=1
    )
    nodes = [json.loads(line) for line in (out / "nodes.jsonl").read_text().splitlines()]
    assert len([row for row in nodes if row["_label"] == "Measurement"]) == 2
    assert report["accepted_rows"] == 2 and report["skipped_rows"] == 1
    assert report["quality_certified"] is False and report["production_default_changed"] is False
    assert {path: path.read_bytes() for path in before} == before
    assert len((out / "source_rows.jsonl").read_text().splitlines()) == 3


def test_full_entity_linking_ablation_is_an_isolated_literal_graph(tmp_path):
    source, registry, hashes = setup(tmp_path)
    with pytest.raises(ValueError, match="explicit.*graph version"):
        build_source_graph(
            source,
            registry,
            hashes,
            tmp_path / "ambiguous",
            expected_papers=1,
            entity_resolution_enabled=False,
        )
    out = tmp_path / "graph-no-entity-resolution"
    report = build_source_graph(
        source,
        registry,
        hashes,
        out,
        graph_version="v2.2-test-no-entity-resolution",
        expected_papers=1,
        entity_resolution_enabled=False,
    )
    nodes = [json.loads(line) for line in (out / "nodes.jsonl").read_text().splitlines()]
    measurements = [node for node in nodes if node["_label"] == "Measurement"]
    materials = [node for node in nodes if node["_label"] == "Material"]
    assert report["entity_resolution_enabled"] is False and report["accepted_rows"] == 2
    assert len(materials) == 2 and len(measurements) == 2
    assert {node["resolution"] for node in materials} == {"entity_linking_disabled_source_row"}
    assert report["material_sidecar_records_used"] is False
    assert {node["source_measurement_id"] for node in materials} == {
        measurement["_key"] for measurement in measurements
    }
    assert all(node["family"] == "unknown" and node["canonical"] is None for node in materials)
    assert {node["source_record_json"] for node in measurements} == {
        json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        for row in (
            json.loads(line) for line in (source / "predictions.jsonl").read_text().splitlines()[:2]
        )
    }


def test_hash_mismatch_and_partial_manifest_abort_before_output(tmp_path):
    source, registry, hashes = setup(tmp_path)
    out = tmp_path / "graph"
    with pytest.raises(ValueError, match="SHA"):
        build_source_graph(
            source, registry, {**hashes, "predictions.jsonl": "0" * 64}, out, expected_papers=1
        )
    assert not out.exists()
    manifest = json.loads((source / "manifest.json").read_text())
    manifest["corpus_complete"] = False
    (source / "manifest.json").write_text(json.dumps(manifest))
    hashes["manifest.json"] = hashlib.sha256((source / "manifest.json").read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="complete"):
        build_source_graph(source, registry, hashes, out, expected_papers=1)
    assert not out.exists()


def test_existing_or_unsafe_output_cannot_be_overwritten(tmp_path):
    source, registry, hashes = setup(tmp_path)
    with pytest.raises(ValueError, match="output"):
        build_source_graph(source, registry, hashes, source / "new", expected_papers=1)
    existing = tmp_path / "already"
    existing.mkdir()
    with pytest.raises(FileExistsError):
        build_source_graph(source, registry, hashes, existing, expected_papers=1)


def test_source_paper_outside_manifest_is_rejected(tmp_path):
    source, registry, hashes = setup(tmp_path)
    rows = [json.loads(line) for line in (source / "predictions.jsonl").read_text().splitlines()]
    rows[0]["paper_id"] = "P2"
    write(source / "predictions.jsonl", rows)
    hashes["predictions.jsonl"] = hashlib.sha256(
        (source / "predictions.jsonl").read_bytes()
    ).hexdigest()
    with pytest.raises(ValueError, match="paper"):
        build_source_graph(source, registry, hashes, tmp_path / "graph", expected_papers=1)
