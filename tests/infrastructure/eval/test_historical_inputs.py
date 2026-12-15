from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.infrastructure.eval import historical_input_probe as probe
from backend.infrastructure.eval import historical_inputs as module
from backend.infrastructure.eval.workflow_protocol import BoundFile
from backend.infrastructure.graph.kg_store import write_graph_files
from backend.infrastructure.graph.source_measurements import SourceMeasurementGraphBuilder
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CANONICAL_UNITS,
    CONDITION_FIELDS,
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bind(path):
    return BoundFile(path=path, sha256=sha(path))


@pytest.fixture
def data(tmp_path, monkeypatch):
    graph = SourceMeasurementGraphBuilder(graph_version="synthetic-source-rows")
    original = []
    for index, (prop, unit) in enumerate(CANONICAL_UNITS.items(), 1):
        row = {
            "paper_id": "P1",
            "material_mention": "sample-A",
            "formula": "Na3V2(PO4)3",
            "property": prop,
            "value": 0.1 if prop == "diffusion_coefficient" else 100.5,
            "unit": unit,
            "chunk_id": f"c{index}",
            "evidence_quote": "Raw α evidence\n" + "原文" * 500,
            "grounding_status": "pass",
            "plausibility": "",
            "modality": "text",
            "source": "synthetic-teacher",
            "current_density_mA_g": 20.0,
            "c_rate": 1.0,
            "voltage_low_V": 2.0,
            "voltage_high_V": 4.0,
            "cycle_number": 100,
            "temperature_C": 25.0,
        }
        # Source graph construction is real; no model is involved.
        graph.add_source_measurement(row, source_input_sha256="a" * 64, source_line_number=index)
        original.append(row)
    paths = write_graph_files(graph.graph, tmp_path / "graph")
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    chunks = corpus / "chunk_preview.jsonl"
    chunks.write_text('{"page_content":"Unchanged input β","metadata":{}}\n')
    report = {
        "chunks": 1,
        "indexed_papers": 1,
        "inputs_sha256": {},
        "artifacts_sha256": {"chunk_preview.jsonl": sha(chunks)},
        "known_incomplete_papers": ["P1"],
    }
    (corpus / "manifest.json").write_text(json.dumps(report))
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "manifest.json").write_text('{"fixture_only":true}\n')
    source = {
        "public_v05_release_identified": True,
        "revision": "synthetic-only",
        "tree": "synthetic-only",
    }
    monkeypatch.setattr(module, "verify_baseline", lambda *a: source)
    monkeypatch.setattr(module, "validate_corpus", lambda *a: (report, chunks))
    return SimpleNamespace(
        nodes=paths["nodes"],
        edges=paths["edges"],
        original=original,
        snapshot=snapshot,
        corpus=corpus,
        root=tmp_path,
        source=source,
    )


def prepare(data, target=None):
    target = target or data.root / "adapted"
    manifest = module.prepare_historical_inputs(
        data.snapshot,
        bind(data.corpus / "manifest.json"),
        bind(data.nodes),
        bind(data.edges),
        target,
    )
    return target, manifest


def test_projection_preserves_every_original_field_sample_condition_and_full_quote(data):
    rows, summary = module.project_source_graph(data.nodes, data.edges)
    assert len(rows) == len(data.original) == summary["source_measurements"] == 6
    for output, original in zip(rows, data.original, strict=True):
        assert all(output[key] == value for key, value in original.items())
        assert output["_s2_source"]["original_source_record"] == original
        assert output["material"] == original["material_mention"] and output["source_name"] == "P1"
        assert output["text"] == original["evidence_quote"] and len(output["text"]) > 829
        assert output["_s2_source"]["human_review_completed"] is False
        assert "cycle_count" not in output
    assert summary["present_conditions_preserved_but_not_read_by_legacy_builder"] == {
        key: 6 for key in CONDITION_FIELDS
    }


def test_unsupported_properties_are_retained_without_invented_legacy_property_alias(data):
    rows, summary = module.project_source_graph(data.nodes, data.edges)
    assert summary["properties_without_native_legacy_field"] == {
        "diffusion_coefficient": 1,
        "energy_density": 1,
    }
    for row in rows:
        if row["property"] in module.LEGACY_PROPERTY_FIELDS:
            assert row[module.LEGACY_PROPERTY_FIELDS[row["property"]]] == row["value"]
        else:
            assert not any(field in row for field in module.LEGACY_PROPERTY_FIELDS.values())


@pytest.mark.parametrize(
    "mutation",
    [
        "duplicate_node",
        "duplicate_material_link",
        "wrong_quote",
        "wrong_source_hash",
        "wrong_chunk",
        "wrong_node_value",
        "wrong_node_unit",
        "wrong_condition",
        "legacy_conflict",
    ],
)
def test_inconsistent_graph_or_lossy_projection_is_rejected(data, mutation):
    nodes = [json.loads(line) for line in data.nodes.read_text().splitlines()]
    edges = [json.loads(line) for line in data.edges.read_text().splitlines()]
    node = next(row for row in nodes if row["_label"] == "Measurement")
    if mutation == "duplicate_node":
        nodes.append(nodes[0])
    elif mutation == "duplicate_material_link":
        edges.append(next(row for row in edges if row["relation"] == "HAS_MEASUREMENT"))
    elif mutation == "wrong_quote":
        next(row for row in edges if row["relation"] == "SUPPORTED_BY")["quote"] = (
            "different evidence"
        )
    elif mutation == "wrong_source_hash":
        node["source_record_sha256"] = "0" * 64
    elif mutation == "wrong_chunk":
        next(row for row in nodes if row["_label"] == "Evidence")["chunk_id"] = "not-the-original"
    elif mutation == "wrong_node_value":
        node["value"] += 1
    elif mutation == "wrong_node_unit":
        node["unit"] = "Ah/g"
    elif mutation == "wrong_condition":
        node["c_rate"] = 2.0
    else:
        raw = json.loads(node["source_record_json"])
        raw["capacity_mAh_g"] = 999
        node["source_record_json"] = json.dumps(
            raw, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        node["source_record_sha256"] = hashlib.sha256(
            node["source_record_json"].encode()
        ).hexdigest()
        next(row for row in edges if row["relation"] == "SUPPORTED_BY")["source_record_sha256"] = (
            node["source_record_sha256"]
        )
    data.nodes.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in nodes))
    data.edges.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in edges))
    with pytest.raises(ValueError):
        module.project_source_graph(data.nodes, data.edges)


def test_inputs_are_new_byte_identical_chunks_and_explicitly_unreviewed(data):
    target, manifest = prepare(data)
    assert (target / "chunk_preview.jsonl").read_bytes() == (
        data.corpus / "chunk_preview.jsonl"
    ).read_bytes()
    assert manifest["known_incomplete_papers"] == ["P1"]
    assert manifest["historical_private_configuration_recovered"] is False
    assert manifest["human_review_completed"] is manifest["qa_evaluated"] is False
    assert module.validate_historical_inputs(target) == manifest
    with pytest.raises(FileExistsError):
        prepare(data)
    assert module.validate_historical_inputs(target) == manifest


@pytest.mark.parametrize("resign", [False, True])
def test_modified_projection_is_rejected_even_if_its_artifact_hash_is_refreshed(data, resign):
    target, manifest = prepare(data)
    path = target / "extraction_preview.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows[0]["material"] = "another sample"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    if resign:
        manifest["artifacts_sha256"][path.name] = sha(path)
        (target / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        module.validate_historical_inputs(target)


def test_source_graph_cannot_be_changed_after_inputs_are_prepared(data):
    target, _ = prepare(data)
    data.edges.write_text(data.edges.read_text() + "{}\n")
    with pytest.raises(ValueError, match="binding changed"):
        module.validate_historical_inputs(target)


@pytest.mark.parametrize("inside", ["snapshot", "corpus", "graph"])
def test_outputs_cannot_be_inserted_into_bound_source_directories(data, inside):
    parent = {"snapshot": data.snapshot, "corpus": data.corpus, "graph": data.nodes.parent}[inside]
    with pytest.raises(ValueError, match="outside original"):
        prepare(data, parent / "new")


def test_native_probe_uses_clean_environment_and_rejects_contradictory_report(data, monkeypatch):
    target, manifest = prepare(data)
    module_file = data.snapshot / "source/backend/fixture.py"
    module_file.parent.mkdir(parents=True)
    module_file.write_text("# synthetic module, never imported by this test\n")
    data.source["files"] = [{"path": "backend/fixture.py", "sha256": sha(module_file)}]
    monkeypatch.setattr(probe, "verify_baseline", lambda *a: data.source)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-outer-credential-never-pass-to-child")
    captured = {}

    def run(args, **kwargs):
        captured.update(args=args, **kwargs)
        report = {
            "status": "verified",
            "chunks_read": 1,
            "records_read": 6,
            "backend_module_origins": {
                "backend.fixture": {
                    "relative_path": "backend/fixture.py",
                    "sha256": sha(module_file),
                }
            },
            "network_attempts": [],
            "model_constructor_attempts": [],
            "native_warning_events": [],
            "model_api_calls": 0,
            "dense_retrieval_verified": False,
            "full_workflow_qa_evaluated": False,
        }
        Path(args[-1]).write_text(json.dumps(report))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(probe.subprocess, "run", run)
    report = probe.probe_historical_inputs(target, data.root / "probe")
    assert report["records_read"] == manifest["projection"]["source_measurements"]
    assert "OPENAI_API_KEY" not in captured["env"] and captured["env"]["PYTHONHASHSEED"] == "0"
    assert "-P" in captured["args"] and "-s" in captured["args"] and "-I" not in captured["args"]
    original_run = run

    def contradictory(args, **kwargs):
        result = original_run(args, **kwargs)
        path = Path(args[-1])
        content = json.loads(path.read_text())
        content["network_attempts"] = ["socket.connect"]
        path.write_text(json.dumps(content))
        return result

    monkeypatch.setattr(probe.subprocess, "run", contradictory)
    with pytest.raises(ValueError, match="invalid source origins"):
        probe.probe_historical_inputs(target, data.root / "bad-probe")
