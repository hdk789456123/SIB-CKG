from __future__ import annotations

import json
from collections import Counter

import pytest

from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder
from backend.infrastructure.graph.kg_store import graph_statistics, write_graph_files
from backend.infrastructure.ingestion.llm_extraction.provenance import sample_key
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    ControlObservationRecord,
    MaterialObservationRecord,
    MeasurementRecord,
)
from scripts.audit_r4b_provenance_graph import audit_graph, main


def _write(graph_dir, nodes, edges, stats, *, sync_counts=True):
    if sync_counts:
        stats["statistics"] = {
            "nodes": len(nodes), "edges": len(edges),
            "nodes_by_label": dict(Counter(row.get("_label") for row in nodes)),
            "edges_by_relation": dict(Counter(row.get("relation") for row in edges)),
        }
    for name, rows in (("nodes.jsonl", nodes), ("edges.jsonl", edges)):
        (graph_dir / name).write_text("".join(json.dumps(row) + "\n" for row in rows))
    (graph_dir / "kg_stats.json").write_text(json.dumps(stats))


def _node(nodes, label, paper_id="P1"):
    return next(row for row in nodes if row["_label"] == label and row.get("paper_id") == paper_id)


def _edge(edges, relation, source=None):
    return next(row for row in edges if row["relation"] == relation and (source is None or row["source"] == source))


@pytest.fixture
def graph(tmp_path):
    builder = KnowledgeGraphBuilder(graph_version="v2.1-r4b-provenance")
    for paper_id in ("P1", "P2"):
        mention, chunk_id = f"NMCP-{paper_id}", f"chunk-{paper_id}"
        quote = f"{mention} was modified with Mg."
        builder.add_measurement(MeasurementRecord(
            paper_id=paper_id, material_mention=mention, formula="Na4MnCr(PO4)3",
            property="specific_capacity", value=130, unit="mAh/g", grounding_status="pass",
            chunk_id=chunk_id, evidence_quote=f"{mention} delivers 130 mAh/g.",
        ))
        builder.add_material_observation(MaterialObservationRecord(
            observation_id=f"obs-{paper_id}", paper_id=paper_id,
            sample_key=sample_key(paper_id, mention), mention=mention, formula="Na4MnCr(PO4)3",
            proposed_dopants=["Mg"], evidence_quote=quote, source_match_status="unique_exact",
            source_chunk_id=chunk_id, source_modality="text",
            candidate_chunk_ids=[chunk_id], input_chunk_ids=[chunk_id],
        ))
    builder.add_control_observation(ControlObservationRecord(
        observation_id="control-P1", paper_id="P1", sample_key=sample_key("P1", "NMCP-P1"),
        mention="NMCP-P1", formula="Na4MnCr(PO4)3",
        evidence_quote="NMCP-P1 is the explicitly reported undoped control.",
        source_match_status="unique_exact", source_chunk_id="control-chunk", source_modality="text",
        candidate_chunk_ids=["control-chunk"], input_chunk_ids=["control-chunk"],
    ))
    write_graph_files(builder.graph, tmp_path)
    nodes = [json.loads(line) for line in (tmp_path / "nodes.jsonl").read_text().splitlines()]
    edges = [json.loads(line) for line in (tmp_path / "edges.jsonl").read_text().splitlines()]
    stats = {
        "version": "v2.1-r4b-provenance", "ontology": "kg-r4b-v2.1", "r4b_provenance": True,
        "recommendation_ready": False, "include_ungrounded": False,
        "statistics": graph_statistics(builder.graph),
        "source_selection": {
            "selected_papers": 2, "selected_current_papers": 2, "eligible_research_papers": 2,
            "corpus_complete": True, "paper_sources": {"P1": "run", "P2": "run"},
        },
    }
    _write(tmp_path, nodes, edges, stats)
    return tmp_path, nodes, edges, stats


def _reject(graph, error):
    directory, nodes, edges, stats = graph
    _write(directory, nodes, edges, stats)
    report = audit_graph(directory)
    assert report["structural_audit_passed"] is False
    assert error in report["errors"], report
    assert report["quality_certified"] is False
    return report


def test_accepts_complete_candidate_only_observation_and_control_graph(graph):
    report = audit_graph(graph[0])
    assert report["structural_audit_passed"] is True, report
    assert report["recommendation_ready"] is False
    assert report["quality_certified"] is False
    assert report["material_observations"] == 2 and report["control_observations"] == 1


def test_accepts_unlocated_legacy_record_without_promoting_it(graph):
    _, nodes, edges, _ = graph
    observation = _node(nodes, "MaterialObservation")
    observation.update(
        claim_status="legacy_unverified", source_match_status="unavailable_legacy",
        source_chunk_id=None, source_modality=None, candidate_chunk_ids=[], input_chunk_ids=[],
    )
    edges[:] = [row for row in edges if not (
        row["source"] == observation["id"] and row["relation"] == "LOCATED_IN"
    )]
    _write(*graph)
    report = audit_graph(graph[0])
    assert report["structural_audit_passed"] is True, report
    assert report["material_claim_statuses"]["legacy_unverified"] == 1


@pytest.mark.parametrize(("updates", "error"), [
    ({"paper_id": "OTHER"}, "invalid_sample_key"),
    ({"sample_key": "forged"}, "invalid_sample_key"),
    ({"mention": "NMCP+P1"}, "invalid_sample_key"),
    ({"formula": "Na3MnCr(PO4)3"}, "observation_formula_material_mismatch"),
    ({"material_id": "wrong"}, "observation_material_cardinality_or_identity"),
    ({"claim_status": "verified"}, "unexpected_observation_claim_or_support_status"),
    ({"claim_status": []}, "unexpected_observation_claim_or_support_status"),
    ({"dopant_support_status": "verified"}, "unexpected_observation_claim_or_support_status"),
    ({"grounding_status": "pass"}, "unexpected_observation_validation_status"),
    ({"claim_status": "legacy_unverified"}, "legacy_claim_status_inconsistent"),
    ({"source_match_status": "verified"}, "invalid_source_match_status"),
    ({"source_match_status": []}, "invalid_source_match_status"),
    ({"source_match_status": "not_found"}, "nonunique_source_has_locator"),
    ({"source_chunk_id": "other"}, "invalid_source_locator_edge"),
    ({"input_chunk_ids": []}, "invalid_source_locator_edge"),
    ({"candidate_chunk_ids": []}, "invalid_source_locator_edge"),
    ({"source_modality": "table"}, "invalid_source_locator_edge"),
    ({"evidence_quote": "fabricated quote"}, "invalid_source_locator_edge"),
])
def test_rejects_invalid_observation_claim_identity_or_locator(graph, updates, error):
    _node(graph[1], "MaterialObservation").update(updates)
    _reject(graph, error)


@pytest.mark.parametrize(("updates", "error"), [
    ({"claim_status": "explicit_undoped"}, "unexpected_observation_claim_or_support_status"),
    ({"control_support_status": "verified"}, "unexpected_observation_claim_or_support_status"),
    ({"control_type": "missing_dopants"}, "unexpected_control_type"),
    ({"source_chunk_id": "wrong"}, "invalid_source_locator_edge"),
    ({"sample_key": "wrong"}, "invalid_sample_key"),
])
def test_rejects_invalid_control_claim_or_identity(graph, updates, error):
    _node(graph[1], "ControlObservation").update(updates)
    _reject(graph, error)


@pytest.mark.parametrize(("updates", "error"), [
    ({"sample_key": "forged"}, "invalid_sample_key"),
    ({"material_mention": "NMCP+P1"}, "invalid_sample_key"),
    ({"grounding_status": ""}, "invalid_measurement_grounding"),
    ({"ontology": "kg-v2.0"}, "wrong_node_version_or_ontology"),
])
def test_rejects_invalid_measurement_contract(graph, updates, error):
    _node(graph[1], "Measurement").update(updates)
    _reject(graph, error)


@pytest.mark.parametrize("relation", ["LOCATED_IN", "CONTROL_LOCATED_IN"])
def test_rejects_cross_paper_evidence_locator(graph, relation):
    _, nodes, edges, _ = graph
    _edge(edges, relation)["target"] = _node(nodes, "Evidence", "P2")["id"]
    _reject(graph, "invalid_source_locator_edge")


def test_rejects_same_paper_wrong_chunk_locator(graph):
    _, nodes, edges, _ = graph
    _edge(edges, "LOCATED_IN")["target"] = next(
        row["id"] for row in nodes if row["_label"] == "Evidence" and row["_key"] == "P1:control-chunk"
    )
    _reject(graph, "invalid_source_locator_edge")


def test_rejects_locator_that_claims_semantic_validation(graph):
    _edge(graph[2], "LOCATED_IN")["locator_only"] = False
    _reject(graph, "invalid_source_locator_edge")


@pytest.mark.parametrize("relation", [
    "ABOUT_MATERIAL", "OBSERVED_IN", "LOCATED_IN", "CONTROL_ABOUT_MATERIAL",
    "CONTROL_OBSERVED_IN", "CONTROL_LOCATED_IN", "FROM", "HAS_MEASUREMENT", "SUPPORTED_BY",
    "REPORTED_IN",
])
def test_rejects_missing_required_provenance_edge(graph, relation):
    error = {
        "ABOUT_MATERIAL": "observation_material_cardinality_or_identity",
        "CONTROL_ABOUT_MATERIAL": "observation_material_cardinality_or_identity",
        "OBSERVED_IN": "observation_publication_chain_incomplete",
        "CONTROL_OBSERVED_IN": "observation_publication_chain_incomplete",
        "LOCATED_IN": "unique_quote_without_exactly_one_locator_edge",
        "CONTROL_LOCATED_IN": "unique_quote_without_exactly_one_locator_edge",
        "FROM": "evidence_publication_chain_incomplete",
        "HAS_MEASUREMENT": "measurement_material_cardinality",
        "SUPPORTED_BY": "measurement_evidence_chain_incomplete",
        "REPORTED_IN": "material_publication_chain_incomplete",
    }[relation]
    graph[2].remove(_edge(graph[2], relation))
    _reject(graph, error)


@pytest.mark.parametrize(("relation", "error"), [
    ("FROM", "evidence_publication_chain_incomplete"),
    ("OBSERVED_IN", "observation_publication_chain_incomplete"),
    ("CONTROL_OBSERVED_IN", "observation_publication_chain_incomplete"),
])
def test_rejects_multiple_or_wrong_publication_parents(graph, relation, error):
    edge = _edge(graph[2], relation)
    graph[2].append({**edge, "target": "Publication:P2"})
    _reject(graph, error)


@pytest.mark.parametrize("relation", ["ASSOCIATED_WITH_MEASUREMENT", "CONTROL_ASSOCIATED_WITH_MEASUREMENT"])
def test_rejects_cross_paper_or_sample_association(graph, relation):
    _edge(graph[2], relation)["target"] = _node(graph[1], "Measurement", "P2")["id"]
    _reject(graph, "cross_paper_or_sample_association")


def test_rejects_forged_matching_keys_even_when_both_sides_agree(graph):
    _node(graph[1], "MaterialObservation")["sample_key"] = "same-forged-key"
    _node(graph[1], "Measurement")["sample_key"] = "same-forged-key"
    _reject(graph, "invalid_sample_key")


def test_rejects_association_to_different_canonical_material_parent(graph):
    _, nodes, edges, _ = graph
    observation = _node(nodes, "MaterialObservation")
    parent = next(row for row in nodes if row["_label"] == "Material")
    other = {**parent, "id": "Material:other", "_key": "other", "formula": "Na3MnCr(PO4)3"}
    nodes.append(other)
    observation.update(material_id="other", formula=other["formula"])
    _edge(edges, "ABOUT_MATERIAL")["target"] = other["id"]
    edges.append({"source": other["id"], "relation": "REPORTED_IN", "target": "Publication:P1"})
    _reject(graph, "association_material_mismatch")


@pytest.mark.parametrize("mutation", ["dangling", "unknown_relation", "wrong_label", "unknown_node", "shared_doping"])
def test_rejects_missing_endpoints_and_illegal_relationship_schema(graph, mutation):
    _, nodes, edges, _ = graph
    error = "invalid_relationship_schema"
    if mutation == "dangling":
        _edge(edges, "FROM")["target"] = "Publication:MISSING"
        error = "missing_edge_endpoint"
    elif mutation == "unknown_relation":
        _edge(edges, "FROM")["relation"] = "INVENTED_RELATION"
    elif mutation == "wrong_label":
        _edge(edges, "LOCATED_IN")["target"] = next(row["id"] for row in nodes if row["_label"] == "Material")
    elif mutation == "unknown_node":
        nodes[0]["_label"] = "InjectedLabel"
        error = "invalid_node_schema"
    else:
        material = next(row["id"] for row in nodes if row["_label"] == "Material")
        element = next(row["id"] for row in nodes if row["_label"] == "Element")
        edges.append({"source": material, "relation": "DOPED_WITH", "target": element})
        error = "unsafe_shared_doped_with_edges_present"
    _reject(graph, error)


@pytest.mark.parametrize(("field", "value", "error"), [
    ("version", "v2.0", "wrong_graph_version"),
    ("ontology", "kg-v2.0", "wrong_ontology_version"),
    ("r4b_provenance", False, "r4b_schema_gate_not_enabled"),
    ("include_ungrounded", True, "ungrounded_measurement_gate_not_closed"),
    ("recommendation_ready", True, "recommendation_gate_not_closed"),
    ("source_selection", {}, "incomplete_corpus_selection"),
])
def test_rejects_version_schema_and_authorization_gate_drift(graph, field, value, error):
    graph[3][field] = value
    _reject(graph, error)


@pytest.mark.parametrize("field", ["selected_papers", "selected_current_papers", "eligible_research_papers"])
def test_rejects_selection_count_drift(graph, field):
    graph[3]["source_selection"][field] = 100
    _reject(graph, "source_selection_count_or_publication_mismatch")


def test_rejects_reported_counts_that_disagree_with_graph_files(graph):
    directory, nodes, edges, stats = graph
    stats["statistics"]["edges"] += 1
    _write(directory, nodes, edges, stats, sync_counts=False)
    report = audit_graph(directory)
    assert "recorded_graph_statistics_mismatch" in report["errors"]
    assert report["structural_audit_passed"] is False


@pytest.mark.parametrize("kind", ["nodes", "edges"])
def test_rejects_duplicate_graph_records(graph, kind):
    target = graph[1] if kind == "nodes" else graph[2]
    target.append(dict(target[0]))
    _reject(graph, "duplicate_or_missing_node_ids" if kind == "nodes" else "duplicate_edges")


def test_malformed_input_fails_audit_and_cli_without_certification(graph, capsys):
    (graph[0] / "nodes.jsonl").write_text("[]\n")
    report = audit_graph(graph[0])
    assert report["errors"] == ["invalid_graph_input"]
    assert report["structural_audit_passed"] is False
    assert main(["--graph-dir", str(graph[0])]) == 1
    assert json.loads(capsys.readouterr().out)["quality_certified"] is False
