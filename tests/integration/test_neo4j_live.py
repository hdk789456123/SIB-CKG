"""Runs against a real Neo4j only when NEO4J_PASSWORD is set (`make neo4j-up` first)."""

from __future__ import annotations

import os

import pytest

from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder
from backend.infrastructure.graph.kg_store import Neo4jGraphStore
from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord
from backend.infrastructure.tools.cypher_guard import guard_cypher
from backend.infrastructure.tools.query_templates import TEMPLATES, render_parameters
from backend.workflows.research.nodes.graph_query import row_to_document

pytestmark = pytest.mark.skipif(not os.environ.get("NEO4J_PASSWORD"), reason="NEO4J_PASSWORD not set")


def test_load_is_idempotent_and_templates_execute() -> None:
    builder = KnowledgeGraphBuilder(graph_version="test")
    builder.add_measurement(
        MeasurementRecord(paper_id="PTEST", material_mention="NNMO", formula="Na2/3Ni1/3Mn2/3O2",
                          property="specific_capacity", value=130.0, unit="mAh/g", c_rate=0.1,
                          grounding_status="pass", evidence_quote="130 mAh/g at 0.1C", chunk_id="c1")
    )
    store = Neo4jGraphStore(os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
                            os.environ.get("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"])
    try:
        first = store.load(builder.graph)
        second = store.load(builder.graph)  # MERGE: a second load must not duplicate anything
        assert first == second
        rows = store.read("MATCH (x:Measurement {paper_id: 'PTEST'}) RETURN count(x) AS n")
        assert rows == [{"n": 1}]
        for name, template in TEMPLATES.items():
            guarded = guard_cypher(template.cypher, trusted_parameters=True)
            store.read(guarded.cypher, render_parameters(name, **{p: None for p in template.parameters if p != "limit"}))
        assert store.read("MATCH (n {paper_id: 'PTEST'}) RETURN count(n) AS n")[0]["n"] >= 1
    finally:
        store.close()


def test_measurement_query_keeps_edge_quote_ids_and_zero_temperature() -> None:
    """Actual Cypher execution gate; never substitute a fake reader for this test."""
    paper_id = "PTEST_QUERY_PROVENANCE_V1"
    material_label = "QUERY_PROVENANCE_FIXTURE_V1"
    builder = KnowledgeGraphBuilder(graph_version="test-query-provenance-v1")
    builder.add_publication(paper_id, title="Query provenance fixture", doi="10.1234/query-fixture")
    for value, temperature in ((130.0, 0.0), (90.0, 25.0)):
        builder.add_measurement(MeasurementRecord(
            paper_id=paper_id, material_mention=material_label,
            property="specific_capacity", value=value, unit="mAh/g", c_rate=0.1,
            temperature_C=temperature, grounding_status="pass",
            evidence_quote=f"{value} mAh/g at {temperature} C", chunk_id="shared-chunk",
        ))
    store = Neo4jGraphStore(os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
                            os.environ.get("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"])
    try:
        store.load(builder.graph)
        store.load(builder.graph)
        query = TEMPLATES["measurements_of_material"].cypher
        rows = store.read(query, render_parameters("measurements_of_material", label=material_label, property="specific_capacity"))
        rows = sorted((row for row in rows if row["paper_id"] == paper_id), key=lambda row: row["value"])
        assert len(rows) == 2
        assert [row["evidence"] for row in rows] == ["90.0 mAh/g at 25.0 C", "130.0 mAh/g at 0.0 C"]
        for row in rows:
            assert row["measurement_id"] and row["material_id"] and row["evidence_id"]
            assert row["publication_id"] == paper_id and row["doi"] == "10.1234/query-fixture"
            document = row_to_document(row, 0, "template")
            assert document.metadata["conditions"]["temperature_C"] == row["temperature_C"]
    finally:
        store.close()
