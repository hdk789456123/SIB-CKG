from __future__ import annotations

import asyncio
import copy
import json
from types import SimpleNamespace

import pytest

from backend.domain.chat import TaskType
from backend.infrastructure.eval.graph_query_binding import (
    BoundGraphQueryTool,
    BoundGraphRowAttestor,
    GraphQueryBindingError,
)
from backend.infrastructure.graph.kg_store import write_graph_files
from backend.infrastructure.graph.source_measurements import SourceMeasurementGraphBuilder
from backend.infrastructure.tools.graph_tool import GraphQueryTool
from backend.infrastructure.tools.query_templates import MEASUREMENT_RETURN_EVIDENCE, TEMPLATES
from backend.infrastructure.tools.text2cypher import Text2Cypher
from backend.workflows.research.contracts import RetrievedContext
from backend.workflows.research.nodes.graph_query import (
    GraphQueryResult,
    make_graph_query_node,
    row_to_document,
)


@pytest.fixture
def graph_row(tmp_path):
    source = {
        "paper_id": "P101",
        "material_mention": "NMO@C",
        "formula": "Na2/3MnO2",
        "property": "specific_capacity",
        "value": 155.0,
        "unit": "mAh/g",
        "value_raw": "155",
        "c_rate": 1.0,
        "cycle_number": 100,
        "temperature_C": 0.0,
        "grounding_status": "pass",
        "grounding_similarity": 1.0,
        "evidence_quote": "NMO@C delivered 155 mAh/g at 1C.",
        "chunk_id": "c1",
        "extraction_run_id": "fixture-source",
    }
    builder = SourceMeasurementGraphBuilder(graph_version="fixture-source")
    node_id = builder.add_source_measurement(
        source, source_input_sha256="a" * 64, source_line_number=1
    )
    builder.add_publication("P101", title="Source study", doi="10.fixture/p1", year=2026)
    files = write_graph_files(builder.graph, tmp_path / "graph")
    nodes = builder.graph.nodes
    node = nodes[node_id]
    parent = next(s for s, r, t in builder.graph.edges if r == "HAS_MEASUREMENT" and t == node_id)
    evidence_id = next(t for s, r, t in builder.graph.edges if r == "SUPPORTED_BY" and s == node_id)
    material = nodes[parent]
    evidence = nodes[evidence_id]
    row = {
        "material": material["label"],
        "formula": material["formula"],
        "family": material["family"],
        "material_id": material["_key"],
        "measurement_id": node["_key"],
        "publication_id": "P101",
        "paper_id": "P101",
        "paper_title": "Source study",
        "doi": "10.fixture/p1",
        "year": 2026,
        "evidence": source["evidence_quote"],
        "evidence_id": evidence["_key"],
        "chunk_id": "c1",
        "evidence_modality": "text",
        "page": None,
        "section": None,
        "table_id": None,
        "figure_id": None,
    }
    for key in (
        "property",
        "value",
        "unit",
        "value_raw",
        "current_density_mA_g",
        "c_rate",
        "voltage_low_V",
        "voltage_high_V",
        "cycle_number",
        "temperature_C",
        "grounding_status",
        "confidence",
        "extraction_run_id",
        "graph_version",
        "ontology",
        "claim_support",
        "data_origin",
        "training_eligible",
        "measurement_identity",
        "source_input_sha256",
        "source_line_number",
        "source_record_sha256",
        "material_mention",
        "sample_key",
        "source_record_json",
    ):
        row[key] = node.get(key)
    return files, row, source


def test_projection_and_bound_row_contract_match_exactly(graph_row):
    import re

    files, row, _ = graph_row
    aliases = set(re.findall(r"\bAS\s+(\w+)", MEASUREMENT_RETURN_EVIDENCE, re.IGNORECASE))
    assert aliases == set(BoundGraphRowAttestor._FIELDS) == set(row)
    attestor = BoundGraphRowAttestor(files["nodes"], files["edges"])
    assert attestor.verify([row])["all_returned_rows_bound"]
    assert attestor.verify([])["rows"] == 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("value", 999.0),
        ("unit", "Wh/kg"),
        ("c_rate", 3.0),
        ("cycle_number", 200),
        ("temperature_C", True),
        ("paper_id", "P999"),
        ("measurement_id", "fabricated"),
        ("material_id", "wrong"),
        ("evidence", "fake quote"),
        ("grounding_status", "reviewed"),
        ("claim_support", "verified"),
        ("source_record_sha256", "b" * 64),
        ("source_line_number", 2),
        ("data_origin", "legacy_regex"),
        ("training_eligible", True),
    ],
)
def test_altered_query_columns_are_rejected_against_the_bound_graph(graph_row, field, value):
    files, row, _ = graph_row
    row = {**row, field: value}
    with pytest.raises(GraphQueryBindingError):
        BoundGraphRowAttestor(files["nodes"], files["edges"]).verify([row])


@pytest.mark.parametrize(
    "field",
    [
        "measurement_identity",
        "source_record_sha256",
        "claim_support",
        "training_eligible",
        "source_record_json",
    ],
)
def test_missing_provenance_fields_are_not_silently_filled(graph_row, field):
    files, row, _ = graph_row
    row = dict(row)
    row.pop(field)
    with pytest.raises(GraphQueryBindingError, match="missing"):
        BoundGraphRowAttestor(files["nodes"], files["edges"]).verify([row])


def test_conflicting_quote_alias_cannot_override_verified_evidence(graph_row):
    files, row, _ = graph_row
    with pytest.raises(GraphQueryBindingError, match="unexpected"):
        BoundGraphRowAttestor(files["nodes"], files["edges"]).verify(
            [{**row, "evidence_quote": "fake citation quote"}]
        )


def test_source_label_formula_and_provenance_survive_query_document_and_citation(graph_row):
    _, row, source = graph_row
    document = row_to_document(row, 0, "template")
    assert document.metadata["material"] == source["material_mention"]
    assert document.metadata["formula"] == source["formula"]
    assert document.metadata["material_composition"] == row["formula"]
    assert document.metadata["claim_support"] == "not_assessed"
    assert document.metadata["source_record_sha256"] == row["source_record_sha256"]
    assert "NMO@C" in document.page_content
    assert "source_record_json" not in document.metadata
    tool = SimpleNamespace(query=lambda _: GraphQueryResult("ok", [row], method="template"))
    result = make_graph_query_node(tool)(
        {
            "query": "capacity",
            "plan_draft": SimpleNamespace(task_type=TaskType.QUANTITATIVE),
            "retrieved_context": RetrievedContext(),
        }
    )
    citation = result["retrieved_context"].citations[0]
    assert citation.material_mention == "NMO@C" and citation.claim_support == "not_assessed"
    assert citation.grounding_status == "pass"


def test_unverified_regex_state_survives_without_becoming_a_grounding_pass(graph_row, tmp_path):
    files, row, _ = graph_row
    nodes = [json.loads(line) for line in files["nodes"].read_text().splitlines()]
    for node in nodes:
        if node["_label"] == "Measurement":
            node.update(grounding_status="", data_origin="legacy_regex", training_eligible=False)
    files["nodes"].write_text("".join(json.dumps(node) + "\n" for node in nodes))
    row = {**row, "grounding_status": "", "data_origin": "legacy_regex", "training_eligible": False}
    attestor = BoundGraphRowAttestor(files["nodes"], files["edges"])
    attestor.verify([row])
    document = row_to_document(row, 0, "template")
    assert (
        document.metadata["grounding_status"] == ""
        and document.metadata["training_eligible"] is False
    )
    assert "legacy_regex" in document.page_content and "not_assessed" in document.page_content
    with pytest.raises(GraphQueryBindingError):
        attestor.verify([{**row, "grounding_status": "pass"}])


def test_text2cypher_repairs_a_result_binding_failure_within_existing_limit(graph_row):
    files, row, _ = graph_row
    attestor = BoundGraphRowAttestor(files["nodes"], files["edges"])
    requests = []

    class Backend:
        async def complete(self, messages):
            requests.append(copy.deepcopy(messages))
            return json.dumps(
                {"cypher": TEMPLATES["top_materials"].cypher.replace("$limit", "1")}
            ), {}

    returned = iter([[{**row, "value": 999}], [row]])
    reader = SimpleNamespace(read=lambda *a, **k: next(returned))
    text2 = Text2Cypher(Backend(), reader, row_validator=attestor.verify)
    # The generation here is synthetic; exercise the actual repair loop with a simple read-only query.
    Backend.complete = lambda self, messages: _complete(requests, messages)
    result = asyncio.run(text2.run("capacity"))
    assert result.status == "ok" and result.attempts == 2 and result.rows == [row]
    assert "query_row_differs_from_bound_graph" in requests[1][-1]["content"]


async def _complete(requests, messages):
    requests.append(copy.deepcopy(messages))
    return json.dumps(
        {
            "cypher": "MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement) RETURN x.value AS value LIMIT 1"
        }
    ), {}


def test_bound_tool_rejects_bad_fallback_rows_and_records_failure(graph_row):
    files, row, _ = graph_row
    attestor = BoundGraphRowAttestor(files["nodes"], files["edges"])
    reader = SimpleNamespace(read=lambda *a, **k: [{**row, "unit": "wrong"}])
    bound = BoundGraphQueryTool(GraphQueryTool(None, reader), attestor)
    with pytest.raises(GraphQueryBindingError):
        bound.query("capacity above 100 mAh/g")
    assert (
        bound.calls[0]["status"] == "failed"
        and bound.calls[0]["error_type"] == "GraphQueryBindingError"
    )


def test_bound_tool_preserves_valid_rows_and_the_native_result_object(graph_row):
    files, row, _ = graph_row
    result = GraphQueryResult("ok", [row], method="fixture")
    delegate = SimpleNamespace(_text2cypher=object(), query=lambda _: result)
    tool = BoundGraphQueryTool(delegate, BoundGraphRowAttestor(files["nodes"], files["edges"]))
    assert tool.query("capacity") is result
    assert tool.calls[0]["all_returned_rows_bound"]


def test_controlled_per_measurement_contract_rejects_unsourced_aggregate(graph_row):
    files, _, _ = graph_row
    with pytest.raises(GraphQueryBindingError):
        BoundGraphRowAttestor(files["nodes"], files["edges"]).verify([{"count": 100}])


@pytest.mark.parametrize('status', ['empty', 'unsupported'])
def test_zero_rows_do_not_claim_verified_graph_hit(graph_row, status):
    files, _, _ = graph_row
    result = GraphQueryResult(status, [], method='template:unsupported')
    delegate = SimpleNamespace(_text2cypher=object(), query=lambda _: result)
    tool = BoundGraphQueryTool(delegate, BoundGraphRowAttestor(files['nodes'], files['edges']))
    tool.query('capacity')
    assert tool.calls[0]['status'] == status
    assert tool.calls[0]['graph_hit'] is False
    assert tool.calls[0]['rows'] == 0


def test_multiple_supports_bind_the_exact_measurement_evidence_pair(graph_row):
    files, row, _ = graph_row
    nodes = [json.loads(line) for line in files['nodes'].read_text().splitlines()]
    edges = [json.loads(line) for line in files['edges'].read_text().splitlines()]
    old = next(n for n in nodes if n['_label'] == 'Evidence')
    extra = {**old, 'id': 'Evidence:second', '_key': 'second', 'chunk_id': 'c2',
             'quotes': ['A second independent source quote.']}
    nodes.append(extra)
    measurement = next(n for n in nodes if n['_label'] == 'Measurement')
    edges.extend([
        {'source': measurement['id'], 'relation': 'SUPPORTED_BY', 'target': extra['id'],
         'quote': extra['quotes'][0]},
        {'source': extra['id'], 'relation': 'FROM', 'target': 'Publication:P101'},
    ])
    files['nodes'].write_text(''.join(json.dumps(n) + '\n' for n in nodes))
    files['edges'].write_text(''.join(json.dumps(e) + '\n' for e in edges))
    attestor = BoundGraphRowAttestor(files['nodes'], files['edges'])
    second = {**row, 'evidence_id': 'second', 'chunk_id': 'c2', 'evidence': extra['quotes'][0]}
    assert attestor.verify([row, second])['unique_measurements'] == 1
    with pytest.raises(GraphQueryBindingError, match='differs'):
        attestor.verify([{**second, 'evidence': row['evidence']}])
