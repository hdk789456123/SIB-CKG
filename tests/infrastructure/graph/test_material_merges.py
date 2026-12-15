from __future__ import annotations

from copy import deepcopy

import pytest

from backend.infrastructure.graph import material_merges as mm
from backend.infrastructure.graph.kg_builder import GraphData
from backend.infrastructure.graph.source_measurements import SOURCE_MEASUREMENT_ONTOLOGY


def graph_fixture():
    graph = GraphData()
    for key, label, formula, family, resolution in (
        ("P1::sample-a", "Sample A", None, "polyanion", "paper_scoped"),
        ("P2::sample-b", "Sample B", None, "polyanion", "paper_scoped"),
        ("mat:Na3V2P3O12", "Na3V2(PO4)3", "Na3V2(PO4)3", "polyanion", "formula"),
        ("mat:NaFeO2", "NaFeO2", "NaFeO2", "layered_oxide", "formula"),
    ):
        graph.add_node("Material", key, label=label, formula=formula, family=family,
                       canonical=key[4:] if resolution == "formula" else None,
                       resolution=resolution, ontology=SOURCE_MEASUREMENT_ONTOLOGY, mentions=[label])
    for number in (1, 2):
        graph.add_node("Publication", f"P{number}", title=f"Paper {number}")
        material = f"Material:P{number}::sample-{'a' if number == 1 else 'b'}"
        measurement = graph.add_node("Measurement", f"source:m{number}",
            measurement_identity="source_row_measurement_v1",
            source_record_sha256=str(number) * 64, source_line_number=number,
            paper_id=f"P{number}", material_mention=f"Sample {number}",
            value=130, unit="mAh/g", cycle_number=100, evidence_quote="Original quote.")
        evidence = graph.add_node("Evidence", f"P{number}:c1", quotes=["Original quote."])
        graph.add_edge(material, "REPORTED_IN", f"Publication:P{number}")
        graph.add_edge(material, "HAS_MEASUREMENT", measurement)
        graph.add_edge(measurement, "SUPPORTED_BY", evidence, quote="Original quote.")
        graph.add_edge(evidence, "FROM", f"Publication:P{number}")
    return graph


def propose(graph=None, **kwargs):
    graph = graph or graph_fixture()
    def embed(texts):
        return [[1.0, 0.0] if "Sample A" in t or "(PO4)" in t
                else [0.0, 1.0] for t in texts]
    return mm.propose_merges(graph, embed, **kwargs)


def decisions(proposal):
    return [{"candidate_id": row["candidate_id"], "decision": "accept",
             "same_material": "yes", "reviewer": "test reviewer",
             "reviewed_at": "2026-12-14T18:00:00+08:00",
             "support_quote": "Sample A is Na3V2(PO4)3.",
             "support_paper_id": "P1"}
            for row in proposal["candidates"] if row["meets_threshold"]]


def apply(graph, proposal, reviews, **kwargs):
    return mm.apply_reviewed_merges(graph, proposal, reviews,
        support_texts={"P1": "Sample A is Na3V2(PO4)3."}, **kwargs)


def test_proposals_rank_only_resolved_same_family_targets_and_preserve_input():
    graph = graph_fixture()
    before = deepcopy(graph)
    result = propose(graph)
    assert graph == before
    assert len(result["materials"]) == 4
    assert len(result["candidates"]) == 2
    first, second = result["candidates"]
    assert first["source_id"] == "Material:P1::sample-a"
    assert first["target_id"] == "Material:mat:Na3V2P3O12"
    assert first["score"] == 1 and first["meets_threshold"]
    assert not second["meets_threshold"]
    assert first["required_review"] and not second["required_review"]
    assert first["source_node"] == graph.nodes[first["source_id"]]
    assert first["target_node"] == graph.nodes[first["target_id"]]


@pytest.mark.parametrize("matrix", [[], [[1.0, 0.0]], [[1.0], [0.0]] * 2,
    [[True, False]] * 4, [[float("nan"), 0.0]] * 4, [[0.0, 0.0]] * 4,
    [[float("inf"), 1.0]] * 4, [["1", "0"]] * 4])
def test_invalid_embedding_matrix_is_rejected(matrix):
    if matrix == [[1.0], [0.0]] * 2:
        matrix = [[1.0], [1.0, 0.0], [1.0], [1.0, 0.0]]
    with pytest.raises(ValueError, match="embedding"):
        mm.propose_merges(graph_fixture(), lambda _: matrix)


@pytest.mark.parametrize("kwargs", [dict(threshold=0), dict(threshold=1.1),
    dict(threshold=float("nan")), dict(threshold=True), dict(top_k=0), dict(top_k=True)])
def test_invalid_candidate_parameters_are_rejected(kwargs):
    with pytest.raises(ValueError):
        propose(**kwargs)


def test_old_graph_measurement_identity_is_not_accepted():
    graph = graph_fixture()
    graph.nodes["Measurement:source:m1"].pop("measurement_identity")
    with pytest.raises(ValueError, match="source.row"):
        propose(graph)


def test_required_first100_is_deterministic_and_covers_all_eligible_if_smaller():
    graph = graph_fixture()
    for i in range(105):
        graph.add_node("Material", f"P3::{i:03d}", label="Sample A", family="polyanion",
            formula=None, canonical=None, resolution="paper_scoped", ontology=SOURCE_MEASUREMENT_ONTOLOGY)
    result = propose(graph)
    required = [r for r in result["candidates"] if r["required_review"]]
    assert len(required) == 100
    assert required == result["candidates"][:100]
    assert result["candidates"] == propose(graph)["candidates"]


def test_merging_requires_explicit_authorization_even_with_valid_decisions():
    graph = graph_fixture()
    proposal = propose(graph)
    with pytest.raises(PermissionError):
        apply(graph, proposal, decisions(proposal))


def test_required_review_cannot_be_blank_or_missing():
    graph = graph_fixture()
    with pytest.raises(ValueError, match="required.*review"):
        apply(graph, propose(graph), [], human_review_authorized=True)


@pytest.mark.parametrize("key,value", [("same_material",""), ("reviewer",""),
    ("reviewed_at","2026-12-14"), ("support_quote","not present in the paper"),
    ("support_paper_id","P2"), ("decision","maybe")])
def test_invalid_human_review_never_changes_graph(key, value):
    graph = graph_fixture()
    proposal = propose(graph)
    reviews = decisions(proposal)
    reviews[0][key] = value
    before = deepcopy(graph)
    with pytest.raises(ValueError):
        apply(graph, proposal, reviews, human_review_authorized=True)
    assert graph == before


def test_duplicate_decisions_are_rejected():
    graph = graph_fixture()
    proposal = propose(graph)
    reviews = decisions(proposal)
    with pytest.raises(ValueError, match="duplicate"):
        apply(graph, proposal, reviews + reviews, human_review_authorized=True)


def test_stale_graph_or_candidate_nodes_are_rejected():
    graph = graph_fixture()
    proposal = propose(graph)
    graph.nodes["Material:P1::sample-a"]["label"] = "Changed"
    with pytest.raises(ValueError, match="graph"):
        apply(graph, proposal, decisions(proposal), human_review_authorized=True)


def test_accepted_merge_preserves_every_source_measurement_and_quote():
    graph = graph_fixture()
    before = deepcopy(graph)
    proposal = propose(graph)
    output, audit = apply(graph, proposal, decisions(proposal), human_review_authorized=True)
    assert graph == before
    assert "Material:P1::sample-a" not in output.nodes
    assert len(output.nodes) == len(graph.nodes) - 1
    assert len(audit) == 1 and audit[0]["source_node"] == graph.nodes["Material:P1::sample-a"]
    for key, value in graph.nodes.items():
        if value["_label"] != "Material":
            assert output.nodes[key] == value
    assert ("Material:mat:Na3V2P3O12", "HAS_MEASUREMENT", "Measurement:source:m1") in output.edges
    for key, value in graph.edges.items():
        if "Material:P1::sample-a" not in key:
            assert output.edges[key] == value


def test_rejections_finish_required_review_without_merging():
    graph = graph_fixture()
    proposal = propose(graph)
    reviews = decisions(proposal)
    reviews[0].update(decision="reject", same_material="no", support_quote="", support_paper_id="")
    output, audit = apply(graph, proposal, reviews, human_review_authorized=True)
    assert output == graph and audit == []


def test_subthreshold_candidate_cannot_be_accepted():
    graph = graph_fixture()
    proposal = propose(graph)
    reviews = decisions(proposal)
    reviews.append({**reviews[0], "candidate_id": proposal["candidates"][1]["candidate_id"]})
    with pytest.raises(ValueError, match="threshold"):
        apply(graph, proposal, reviews, human_review_authorized=True)


def test_conflicting_edge_attributes_are_not_silently_lost():
    graph = graph_fixture()
    graph.add_edge("Material:P1::sample-a", "REPORTED_IN", "Publication:P1", detail="source")
    graph.edges[("Material:P1::sample-a", "REPORTED_IN", "Publication:P1")]["detail"] = "source"
    graph.add_edge("Material:mat:Na3V2P3O12", "REPORTED_IN", "Publication:P1", detail="target")
    proposal = propose(graph)
    with pytest.raises(ValueError, match="edge.*conflict"):
        apply(graph, proposal, decisions(proposal), human_review_authorized=True)


def test_two_accepted_targets_for_same_source_are_rejected():
    graph = graph_fixture()
    graph.add_node("Material", "mat:alternate", label="Na3V2(PO4)3 variant",
        formula="Na3V2(PO4)3", canonical="alternate", family="polyanion",
        resolution="formula", ontology=SOURCE_MEASUREMENT_ONTOLOGY)
    proposal = propose(graph)
    with pytest.raises(ValueError, match="conflicting accepted targets"):
        apply(graph, proposal, decisions(proposal), human_review_authorized=True)


def test_candidate_scores_or_required_flags_cannot_be_edited():
    graph = graph_fixture()
    proposal = propose(graph)
    reviews = decisions(proposal)
    proposal["candidates"][0]["required_review"] = False
    with pytest.raises(ValueError, match="rankings"):
        apply(graph, proposal, reviews, human_review_authorized=True)


def test_saved_embedding_change_cannot_reuse_old_rankings():
    graph = graph_fixture()
    proposal = propose(graph)
    reviews = decisions(proposal)
    proposal["vectors"][0] = [0.6, 0.8]
    with pytest.raises(ValueError, match="rankings"):
        apply(graph, proposal, reviews, human_review_authorized=True)


def test_first100_review_must_be_complete_even_for_one_accepted_pair():
    graph = graph_fixture()
    graph.nodes["Material:P2::sample-b"]["label"] = "Sample A"
    proposal = propose(graph)
    reviews = decisions(proposal)
    assert len(reviews) == 2
    with pytest.raises(ValueError, match="required.*review"):
        apply(graph, proposal, reviews[:1], human_review_authorized=True)


def test_malformed_vectors_with_valid_row_count_fail_before_proposal():
    with pytest.raises(ValueError, match="embedding"):
        mm.propose_merges(graph_fixture(), lambda texts: [None for _ in texts])


def test_node_dictionary_order_does_not_change_proposal_identities():
    graph = graph_fixture()
    first = propose(graph)
    graph.nodes = dict(reversed(list(graph.nodes.items())))
    graph.edges = dict(reversed(list(graph.edges.items())))
    second = propose(graph)
    assert first["graph_sha256"] == second["graph_sha256"]
    assert first["candidates"] == second["candidates"]


def test_no_sources_or_no_resolved_targets_produces_no_identity_claim():
    for resolution in ("formula", "paper_scoped"):
        graph = graph_fixture()
        for node in graph.nodes.values():
            if node["_label"] == "Material":
                node.update(resolution=resolution, canonical="known" if resolution == "formula" else None)
        assert propose(graph)["candidates"] == []
