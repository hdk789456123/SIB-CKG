from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from backend.domain.chat import TaskType
from backend.domain.citation import Citation
from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder
from backend.infrastructure.graph.kg_store import Neo4jGraphStore
from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord
from backend.infrastructure.tools.cypher_guard import guard_cypher
from backend.infrastructure.tools.query_templates import TEMPLATES
from backend.infrastructure.tools.text2cypher import FEW_SHOT
from backend.workflows.research.contracts import RetrievedContext
from backend.workflows.research.nodes.graph_query import (
    GraphQueryResult,
    make_graph_query_node,
    row_to_document,
)


def _row(**overrides):
    return {
        "material": "NVP", "material_id": "mat1", "measurement_id": "m1",
        "paper_id": "P1", "publication_id": "P1", "doi": "10.1234/p1", "paper_title": "Study",
        "property": "specific_capacity", "value": 118.0, "value_raw": "118", "unit": "mAh/g",
        "evidence": "118 mAh/g at 1 C", "evidence_id": "P1:c1", "chunk_id": "c1",
        "current_density_mA_g": 100, "c_rate": 1, "voltage_low_V": 2.0, "voltage_high_V": 4.0,
        "cycle_number": 100, "temperature_C": 0.0, "grounding_status": "pass", "confidence": 0.95,
        "extraction_run_id": "run1", "graph_version": "v2.0", "ontology": "kg-v2.0",
        **overrides,
    }


def _query(rows, existing=()):
    tool = SimpleNamespace(query=lambda _: GraphQueryResult("ok", rows, method="template"))
    return make_graph_query_node(tool)({
        "query": "capacity", "plan_draft": SimpleNamespace(task_type=TaskType.QUANTITATIVE),
        "retrieved_context": RetrievedContext(citations=list(existing)),
    })["retrieved_context"]


def test_query_preserves_numeric_record_provenance_conditions_and_zero_temperature():
    row = _row()
    document = row_to_document(row, 2, "template")
    keys = (
        "material", "material_id", "measurement_id", "publication_id", "doi", "property", "value",
        "unit", "value_raw", "grounding_status", "confidence", "extraction_run_id", "graph_version", "ontology",
        "current_density_mA_g", "c_rate", "voltage_low_V", "voltage_high_V", "cycle_number", "temperature_C",
    )
    assert {key: document.metadata.get(key) for key in keys} == {key: row[key] for key in keys}
    assert document.metadata["conditions"] == {key: row[key] for key in keys[-6:]}
    assert "0.0 °C" in document.page_content
    citation = _query([row]).citations[0]
    assert (citation.measurement_id, citation.publication_id, citation.doi) == ("m1", "P1", "10.1234/p1")
    assert citation.evidence_quote == row["evidence"]


@pytest.mark.parametrize("page", [None, 4])
def test_query_keeps_distinct_evidence_in_same_paper_even_with_shared_page(page):
    first = _row(page=page)
    second = _row(page=page, measurement_id="m2", chunk_id="c2", evidence_id="P1:c2", evidence="99 mAh/g")
    context = _query([first, second, first])
    assert [c.chunk_id for c in context.citations] == ["c1", "c2"]
    assert [c.evidence_quote for c in context.citations] == ["118 mAh/g at 1 C", "99 mAh/g"]


def test_query_keeps_distinct_publications_with_same_title():
    context = _query([_row(), _row(paper_id="P2", publication_id="P2", doi="10.1234/p2")])
    assert [citation.paper_id for citation in context.citations] == ["P1", "P2"]


@pytest.mark.parametrize("row", [
    {"paper_title": "Unsourced title", "value": 1},
    {"paper_id": "P1", "value": 1},
    {"paper_title": "Unsourced title", "evidence": "quote"},
])
def test_query_does_not_invent_citations_without_publication_and_evidence_anchor(row):
    context = _query([row])
    assert len(context.documents) == 1  # raw result is still available as supplemental context
    assert context.citations == []


def test_query_uses_doi_when_paper_id_and_title_are_absent():
    context = _query([{"doi": "10.1234/p1", "evidence": "118 mAh/g", "value": 118}])
    assert len(context.citations) == 1
    assert context.citations[0].source_title == "10.1234/p1"


def test_query_preserves_false_numeric_permissions_and_full_quote():
    quote = "118 mAh/g " + "long supporting context " * 30
    row = _row(evidence=quote, numeric_use_allowed=False, measurement_eligible=False, reading_confidence="low")
    context = _query([row])
    assert context.documents[0].metadata["numeric_use_allowed"] is False
    assert context.citations[0].numeric_use_allowed is False
    assert context.citations[0].measurement_eligible is False
    assert context.citations[0].reading_confidence == "low"
    assert context.citations[0].evidence_quote == quote


@pytest.mark.parametrize("evidence,expected", [
    (["118 mAh/g"], "118 mAh/g"),
    (["118 mAh/g", "99 mAh/g"], ""),
    ([], ""),
])
def test_legacy_quote_lists_are_used_only_when_unambiguous(evidence, expected):
    document = row_to_document(_row(evidence=evidence), 0, "text2cypher")
    assert document.metadata["evidence_quote"] == expected
    if not expected:
        assert "Evidence:" not in document.page_content


def test_explicit_measurement_quote_wins_over_chunk_aggregate():
    document = row_to_document(_row(evidence=["118 mAh/g", "99 mAh/g"], evidence_quote="118 mAh/g"), 0, "text2cypher")
    assert document.metadata["evidence_quote"] == "118 mAh/g"
    assert "99 mAh/g" not in document.page_content


def test_query_preserves_existing_citation_and_merges_same_source_location():
    existing = Citation(source_title="Study", page=4, modality="text")
    context = _query([_row(page=4), _row(page=4)], [existing])
    assert context.citations == [existing]


@pytest.mark.parametrize("name", [name for name in TEMPLATES if name != "family_statistics"])
def test_measurement_templates_project_edge_quote_and_full_record(name):
    query = TEMPLATES[name].cypher
    guard_cypher(query, trusted_parameters=True)
    assert "[support:SUPPORTED_BY]" in query
    assert "support.quote" in query
    assert "e.quotes AS evidence" not in query
    assert "size(e.quotes) = 1" in query  # no ambiguous aggregate fallback
    for field in ("measurement_id", "material_id", "publication_id", "doi", "temperature_C", "grounding_status", "confidence"):
        assert f" AS {field}" in query


def test_text2cypher_examples_use_same_traceable_measurement_contract():
    examples = [json.loads(line)["cypher"] for line in FEW_SHOT.splitlines() if line.startswith('{"cypher":')]
    assert len(examples) == 2  # C1 restores AI-R4-001 examples (AI-R4-003)
    for query in examples:
        guard_cypher(query)
        assert "support.quote" in query
        assert " AS measurement_id" in query
        assert " AS temperature_C" in query
        assert " AS cycle_number" in query
        assert "e.quotes AS evidence" not in query


def test_loader_keeps_measurement_edge_quotes_separate_from_aggregate_chunk():
    builder = KnowledgeGraphBuilder()
    for value in (118.0, 99.0):
        builder.add_measurement(MeasurementRecord(
            paper_id="P1", material_mention="NVP", formula="Na3V2(PO4)3",
            property="specific_capacity", value=value, unit="mAh/g", temperature_C=0.0,
            grounding_status="pass", chunk_id="c1", evidence_quote=f"{value} mAh/g",
        ))
    calls = []

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def run(self, cypher, **kwargs):
            calls.append((cypher, kwargs))

    store = Neo4jGraphStore(driver=SimpleNamespace(session=lambda **_: Session()))
    store.load(builder.graph)
    support_rows = [row for query, params in calls if "[r:SUPPORTED_BY]" in query for row in params["rows"]]
    assert len(support_rows) == 2
    assert {row["props"]["quote"] for row in support_rows} == {"118.0 mAh/g", "99.0 mAh/g"}
    assert len({row["t"] for row in support_rows}) == 1
    evidence_rows = [row for query, params in calls if "MERGE (n:Evidence" in query for row in params["rows"]]
    assert evidence_rows[0]["quotes"] == ["118.0 mAh/g", "99.0 mAh/g"]
