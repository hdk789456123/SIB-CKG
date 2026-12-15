from __future__ import annotations

from copy import deepcopy

import pytest

from backend.infrastructure.graph.source_measurements import SourceMeasurementGraphBuilder


def record(**changes):
    return {"paper_id": "P0594", "material_mention": "NMO", "formula": "Na0.67MnO2",
            "property": "diffusion_coefficient", "value": 1e-11, "unit": "cm2/s",
            "evidence_quote": "The NMO value ranges from 1e-12 to 1e-11 cm2/s.",
            "grounding_status": "pass", "plausibility": "", "chunk_id": "a" * 16,
            "extraction_run_id": "frozen-run", **changes}


def add(builder, row, line=1, source_sha="a" * 64):
    return builder.add_source_measurement(row, source_input_sha256=source_sha, source_line_number=line)


def test_different_samples_and_quotes_cannot_share_measurement():
    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    original = record()
    modified = record(material_mention="NMO/1CeO2", evidence_quote="Modified NMO ranges from 1e-11 to 1e-10 cm2/s.")
    first, second = add(builder, original), add(builder, modified, 2)
    assert first != second
    assert len([node for node in builder.graph.nodes.values() if node["_label"] == "Material"]) == 1
    for identifier, row in ((first, original), (second, modified)):
        node = builder.graph.nodes[identifier]
        assert node["material_mention"] == row["material_mention"]
        edges = [(key, value) for key, value in builder.graph.edges.items() if key[0] == identifier and key[1] == "SUPPORTED_BY"]
        assert len(edges) == 1 and edges[0][1]["quote"] == row["evidence_quote"]


def test_equal_values_with_different_quotes_same_chunk_are_retained():
    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    first = add(builder, record())
    second = add(builder, record(evidence_quote="Another sentence states 1e-11 cm2/s."), 2)
    assert first != second
    assert len([node for node in builder.graph.nodes.values() if node["_label"] == "Measurement"]) == 2
    assert len([key for key in builder.graph.edges if key[1] == "SUPPORTED_BY"]) == 2


def test_source_identity_is_portable_repeatable_and_row_scoped():
    first = SourceMeasurementGraphBuilder(graph_version="first")
    second = SourceMeasurementGraphBuilder(graph_version="second")
    row = record()
    identifier = add(first, row)
    assert add(first, deepcopy(row)) == identifier
    assert add(second, deepcopy(row)) == identifier
    assert add(first, row, 2) != identifier
    assert add(first, row, 1, "b" * 64) != identifier
    assert len([node for node in first.graph.nodes.values() if node["_label"] == "Measurement"]) == 3


def test_conflicting_payload_for_existing_source_location_is_rejected_before_mutation():
    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    add(builder, record())
    before = deepcopy(builder.graph)
    with pytest.raises(ValueError, match="source location"):
        add(builder, record(value=2e-11))
    assert builder.graph == before


@pytest.mark.parametrize("row", [record(grounding_status="fail"), record(grounding_status=""), record(plausibility="implausible")])
def test_source_graph_keeps_grounding_and_plausibility_gates(row):
    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    assert add(builder, row) is None
    assert not builder.graph.nodes


@pytest.mark.parametrize("changes", [{"value": True}, {"value": "1e-11"}, {"value": float("inf")}, {"unit": "%"}])
def test_invalid_record_fails_without_creating_nodes(changes):
    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    with pytest.raises(ValueError):
        add(builder, record(**changes))
    assert not builder.graph.nodes


@pytest.mark.parametrize("source_sha,line", [("bad", 1), ("a" * 64, 0), ("a" * 64, True), ("A" * 64, 1)])
def test_missing_or_invalid_source_binding_is_rejected(source_sha, line):
    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    with pytest.raises(ValueError):
        add(builder, record(), line, source_sha)
    assert not builder.graph.nodes


def test_measurements_require_explicit_source_binding():
    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    with pytest.raises(ValueError, match="source"):
        builder.add_measurement(record())


def test_sample_case_and_formula_changes_preserve_source_records():
    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    first = add(builder, record(material_mention="NMO", formula="Na0.67MnO2"))
    second = add(builder, record(material_mention="nmo", formula="Na0.67NiO2"), 2)
    assert builder.graph.nodes[first]["sample_key"] != builder.graph.nodes[second]["sample_key"]
    parents = {target: source for source, relation, target in builder.graph.edges if relation == "HAS_MEASUREMENT"}
    assert parents[first] != parents[second]


@pytest.mark.parametrize("cycle", [1.5, -1, True, "100"])
def test_source_conditions_cannot_be_truncated_or_coerced(cycle):
    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    with pytest.raises(ValueError):
        add(builder, record(cycle_number=cycle))
    assert not builder.graph.nodes


def test_source_payload_and_quote_are_exactly_preserved():
    import json

    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    row = record(extra_original_metadata={"source_note": "retain"}, temperature_C=0)
    identifier = add(builder, row)
    node = builder.graph.nodes[identifier]
    assert json.loads(node["source_record_json"]) == row
    assert node["temperature_C"] == 0 and node["source_line_number"] == 1


def test_numeric_precision_loss_is_rejected_before_creating_a_measurement():
    builder = SourceMeasurementGraphBuilder(graph_version="test-source")
    with pytest.raises(ValueError, match="precision"):
        add(builder, record(value=2**60 + 1))
    assert not builder.graph.nodes


def test_legacy_measurement_identity_stays_unchanged():
    from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder
    from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord

    builder = KnowledgeGraphBuilder()
    builder.add_measurement(MeasurementRecord.model_validate(record()))
    builder.add_measurement(MeasurementRecord.model_validate(record(material_mention="NMO/1CeO2")))
    assert len([node for node in builder.graph.nodes.values() if node["_label"] == "Measurement"]) == 1
