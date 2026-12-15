from __future__ import annotations

import importlib.util
import json
from copy import deepcopy
from pathlib import Path

import pytest

from backend.infrastructure.graph.kg_store import write_graph_files
from backend.infrastructure.graph.source_measurements import SourceMeasurementGraphBuilder


@pytest.fixture
def script():
    spec = importlib.util.spec_from_file_location("audit_rows", Path(__file__).resolve().parents[3] / "scripts/kg_quality_sample.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _graph(tmp_path):
    builder = SourceMeasurementGraphBuilder(graph_version="review-fixture")
    for number, mention in enumerate(("NMO", "NMO/1CeO2"), 1):
        builder.add_source_measurement({
            "paper_id": "P0594", "material_mention": mention, "formula": "Na0.67MnO2/CeO2",
            "property": "diffusion_coefficient", "value": 1e-11, "unit": "cm2/s",
            "evidence_quote": f"{mention} has diffusion of 1e-11 cm2/s.", "chunk_id": "shared",
            "grounding_status": "pass", "voltage_low_V": 2, "temperature_C": 0,
        }, source_input_sha256="a" * 64, source_line_number=number)
    write_graph_files(builder.graph, tmp_path)
    nodes = {row["id"]: row for row in map(json.loads, (tmp_path / "nodes.jsonl").read_text().splitlines())}
    edges = list(map(json.loads, (tmp_path / "edges.jsonl").read_text().splitlines()))
    return nodes, edges


def test_audit_rows_preserve_measurement_quote_sample_conditions_and_source(tmp_path, script):
    nodes, edges = _graph(tmp_path)
    original = deepcopy((nodes, edges))
    rows = script._build_audit_rows(nodes, edges)
    assert len(rows) == 2
    for number, row in enumerate(rows, 1):
        measurement = nodes[row["measurement_node_id"]]
        support = next(edge for edge in edges if edge["source"] == row["measurement_node_id"] and edge["relation"] == "SUPPORTED_BY")
        assert row["evidence_quote"] == support["quote"]
        assert " | " not in row["evidence_quote"]
        assert row["material_label"] == row["material_mention"] == measurement["material_mention"]
        assert row["material_formula"] == "Na0.67MnO2/CeO2"
        assert row["evidence_id"] == support["target"]
        assert row["chunk_id"] == "shared"
        assert row["quote_source"] == "support_edge"
        assert row["source_line_number"] == number
        assert row["source_input_sha256"] == "a" * 64
        assert row["claim_support"] == "not_assessed"
        assert row["temperature_C"] == 0 and row["voltage_low_V"] == 2
        assert row["correct"] == row["note"] == ""
    assert (nodes, edges) == original


@pytest.mark.parametrize("quotes,expected,source", [
    (["one quote"], "one quote", "single_evidence_quote"),
    ("one quote", "one quote", "single_evidence_quote"),
    ('["one quote"]', "one quote", "single_evidence_quote"),
    (["one", "two"], "", "unavailable_ambiguous"),
    ('["one", "two"]', "", "unavailable_ambiguous"),
    ([], "", "unavailable"),
    ("[broken json", "", "unavailable"),
])
def test_missing_edge_quote_never_joins_multiple_evidence_quotes(tmp_path, script, quotes, expected, source):
    nodes, edges = _graph(tmp_path)
    for edge in edges:
        if edge["relation"] == "SUPPORTED_BY":
            edge.pop("quote", None)
            nodes[edge["target"]]["quotes"] = quotes
    rows = script._build_audit_rows(nodes, edges)
    assert all(row["evidence_quote"] == expected and row["quote_source"] == source for row in rows)


def test_out_dir_keeps_existing_sample_and_never_overwrites_labels(tmp_path, script, monkeypatch):
    graph = tmp_path / "kg" / "fixture"
    _graph(graph)
    monkeypatch.setattr(script, "KG_DIR", tmp_path / "kg")
    out = tmp_path / "new-review"
    assert script.main(["--version", "fixture", "--out-dir", str(out), "--n", "2"]) == 0
    sample = out / "sample.csv"
    sample.write_text(sample.read_text() + "human addition\n")
    before = sample.read_bytes()
    assert script.main(["--version", "fixture", "--out-dir", str(out), "--n", "2"]) != 0
    assert sample.read_bytes() == before
    stats = json.loads((out / "sample_stats.json").read_text())
    assert stats["audit_schema"] == "measurement_source_review_v2"
    assert stats["graph_nodes_sha256"] and stats["graph_edges_sha256"]


def test_existing_default_sample_is_also_protected(tmp_path, script, monkeypatch):
    _graph(tmp_path / "kg" / "fixture")
    monkeypatch.setattr(script, "KG_DIR", tmp_path / "kg")
    monkeypatch.setattr(script, "OUT_BASE", tmp_path / "out")
    assert script.main(["--version", "fixture", "--n", "2"]) == 0
    sample = tmp_path / "out/fixture/sample.csv"
    before = sample.read_bytes()
    assert script.main(["--version", "fixture", "--n", "2"]) != 0
    assert sample.read_bytes() == before
