from __future__ import annotations

import json

import pytest

from backend.infrastructure.eval.controlled_resources import ResourceNotReady, verify_unlinked_graph
from backend.infrastructure.graph.entity_resolution import LiteralEntityResolver
from backend.infrastructure.graph.kg_store import write_graph_files
from backend.infrastructure.graph.source_measurements import SourceMeasurementGraphBuilder
from backend.infrastructure.graph.v2_retrieval import graph_v2_retrieve


def record(mention, formula, line):
    return {
        "paper_id": "PTEST",
        "material_mention": mention,
        "formula": formula,
        "property": "specific_capacity",
        "value": 100 + line,
        "unit": "mAh/g",
        "evidence_quote": f"{mention} reports {100 + line} mAh/g.",
        "chunk_id": f"chunk-{line}",
        "grounding_status": "pass",
        "grounding_similarity": 1.0,
        "extraction_run_id": "ablation-fixture",
    }


def test_literal_resolver_never_reads_alias_or_formula():
    resolver = LiteralEntityResolver()
    first = resolver.resolve(paper_id="PTEST", mention="NVP", formula="Na3V2(PO4)3")
    second = resolver.resolve(paper_id="PTEST", mention="NVP", formula="Na3V2(PO4)3")
    other_paper = resolver.resolve(paper_id="POTHER", mention="NVP", formula="Na3V2(PO4)3")
    assert first.resolution == "paper_scoped_literal"
    assert first.formula == "Na3V2(PO4)3" and first.canonical is None
    assert first.family == "unknown" and first.composition is None
    assert first.material_id == second.material_id != other_paper.material_id
    case_variant = resolver.resolve(paper_id="PTEST", mention="nvp", formula="Na3V2(PO4)3")
    assert case_variant.material_id != first.material_id


def test_literal_source_graph_keeps_formula_and_sample_rows_without_merging(tmp_path):
    builder = SourceMeasurementGraphBuilder(
        graph_version="literal-ablation",
        entity_resolution_enabled=False,
    )
    first = builder.add_source_measurement(
        record("NVP", "Na3V2(PO4)3", 1), source_input_sha256="a" * 64, source_line_number=1
    )
    second = builder.add_source_measurement(
        record("NVP/C", "Na3V2(PO4)3/C", 2), source_input_sha256="a" * 64, source_line_number=2
    )
    assert first != second
    materials = [node for node in builder.graph.nodes.values() if node["_label"] == "Material"]
    assert len(materials) == 2
    assert {node["resolution"] for node in materials} == {"entity_linking_disabled_source_row"}
    assert {node["family"] for node in materials} == {"unknown"}
    assert {node["formula"] for node in materials} == {"Na3V2(PO4)3", "Na3V2(PO4)3/C"}
    assert all("canonical" not in node or node["canonical"] is None for node in materials)
    assert {node["source_measurement_id"] for node in materials} == {
        first.removeprefix("Measurement:"),
        second.removeprefix("Measurement:"),
    }
    assert len({node["_key"] for node in materials}) == 2
    write_graph_files(builder.graph, tmp_path / "graph")


def test_repeated_identical_labels_never_merge_in_full_ablation():
    builder = SourceMeasurementGraphBuilder(
        graph_version="literal", entity_resolution_enabled=False
    )
    for line in (1, 2):
        builder.add_source_measurement(
            record("NVP", "Na3V2(PO4)3", line),
            source_input_sha256="a" * 64,
            source_line_number=line,
        )
    materials = [node for node in builder.graph.nodes.values() if node["_label"] == "Material"]
    assert len(materials) == 2 and len({node["_key"] for node in materials}) == 2
    with pytest.raises(ValueError, match="source measurement rows only"):
        builder.add_material_record(None)


@pytest.mark.parametrize("enabled", [False, True])
def test_full_ablation_resource_gate_checks_real_material_identity(tmp_path, enabled):
    builder = SourceMeasurementGraphBuilder(
        graph_version="fixture", entity_resolution_enabled=enabled
    )
    for line in (1, 2):
        builder.add_source_measurement(
            record("NVP", "Na3V2(PO4)3", line),
            source_input_sha256="b" * 64,
            source_line_number=line,
        )
    directory = tmp_path / "graph"
    write_graph_files(builder.graph, directory)
    if enabled:
        with pytest.raises(ResourceNotReady):
            verify_unlinked_graph(directory / "nodes.jsonl", directory / "edges.jsonl")
    else:
        assert verify_unlinked_graph(directory / "nodes.jsonl", directory / "edges.jsonl") == {
            "material_nodes": 2,
            "source_measurements": 2,
            "no_material_identity_merges": True,
        }
        nodes = [json.loads(line) for line in (directory / "nodes.jsonl").read_text().splitlines()]
        next(row for row in nodes if row["_label"] == "Material")["formula"] = "changed"
        (directory / "nodes.jsonl").write_text("".join(json.dumps(row) + "\n" for row in nodes))
        with pytest.raises(ResourceNotReady, match="material_still_resolved"):
            verify_unlinked_graph(directory / "nodes.jsonl", directory / "edges.jsonl")


def test_query_ablation_uses_literal_surface_only_and_rejects_formula_equivalence(tmp_path):
    builder = SourceMeasurementGraphBuilder(
        graph_version="literal-ablation",
        entity_resolution_enabled=False,
    )
    builder.add_source_measurement(
        record("NVP", "Na3V2(PO4)3", 1), source_input_sha256="a" * 64, source_line_number=1
    )
    builder.add_source_measurement(
        record("NVP/C", "Na3V2(PO4)3/C", 2), source_input_sha256="a" * 64, source_line_number=2
    )
    directory = tmp_path / "graph"
    write_graph_files(builder.graph, directory)
    aliases = tmp_path / "aliases.csv"
    aliases.write_text("alias,formula\nNVP,Na3V2(PO4)3\n")
    literal, _, _ = graph_v2_retrieve(
        "NVP capacity",
        graph_dir=directory,
        aliases_path=aliases,
        entity_resolution_enabled=False,
        top_k=10,
    )
    normalized, _, _ = graph_v2_retrieve(
        "Na0.67V2(PO4)3 capacity",
        graph_dir=directory,
        aliases_path=aliases,
        entity_resolution_enabled=False,
        top_k=10,
    )
    assert {doc.metadata["material_mention"] for doc in literal} == {"NVP"}
    assert normalized == []


def test_literal_source_label_match_is_separate_from_alias_and_composition_match(tmp_path):
    builder = SourceMeasurementGraphBuilder(
        graph_version="literal-ablation",
        entity_resolution_enabled=False,
    )
    for line, mention, formula in (
        (1, "NVP", "Na3V2(PO4)3"),
        (2, "NVP/C", "Na3V2(PO4)3/C"),
    ):
        builder.add_source_measurement(
            record(mention, formula, line), source_input_sha256="b" * 64, source_line_number=line
        )
    directory = tmp_path / "graph"
    write_graph_files(builder.graph, directory)
    aliases = tmp_path / "aliases.csv"
    aliases.write_text("alias,formula\nNVP,Na3V2(PO4)3\n")
    exact, _, _ = graph_v2_retrieve(
        "NVP/C capacity",
        graph_dir=directory,
        aliases_path=aliases,
        entity_resolution_enabled=False,
        top_k=10,
    )
    shorter_prefix, _, _ = graph_v2_retrieve(
        "NVP capacity",
        graph_dir=directory,
        aliases_path=aliases,
        entity_resolution_enabled=False,
        top_k=10,
    )
    assert {doc.metadata["material_mention"] for doc in exact} == {"NVP/C"}
    assert {doc.metadata["material_mention"] for doc in shorter_prefix} == {"NVP"}
    assert all(doc.metadata["measurement_identity"] == "source_row_measurement_v1" for doc in exact)
