"""Query-side material entity linking: alias, formula normalization, vector fallback."""

from __future__ import annotations

import networkx as nx
import pytest

from backend.infrastructure.graph.entity_linking import (
    VectorMaterialLinker,
    link_query,
    link_query_entities,
    material_matches,
)
from backend.infrastructure.graph.entity_resolution import AliasTable
from backend.infrastructure.graph.retrieval import retrieve_from_graph

ALIASES = AliasTable(aliases={"nvp": "Na3V2(PO4)3", "nvpf": "Na3V2(PO4)2F3"})


def test_alias_level_expands_abbreviation_to_formula() -> None:
    linked = link_query("NVP 在 2C 下的比容量", ALIASES)
    assert [e.level for e in linked.entities] == ["alias"]
    entity = linked.entities[0]
    assert entity.mention == "nvp"
    assert entity.family == "polyanion"
    assert entity.composition is not None


def test_alias_level_respects_word_boundaries() -> None:
    linked = link_query("NVPF 的电压平台", ALIASES)
    assert [e.mention for e in linked.entities] == ["nvpf"]


def test_formula_level_normalizes_fractional_stoichiometry() -> None:
    linked = link_query("Na2/3Ni1/3Mn2/3O2 的循环保持率", ALIASES)
    assert len(linked.entities) == 1
    assert linked.entities[0].level == "formula"
    assert linked.entities[0].family == "layered_oxide"


def test_material_matches_fractional_against_decimal() -> None:
    assert material_matches("Na2/3Ni1/3Mn2/3O2", "Na0.67Ni0.33Mn0.67O2")
    assert material_matches("Na0.67Ni0.33Mn0.67O2", "Na2/3Ni1/3Mn2/3O2")


def test_material_matches_rejects_different_composition() -> None:
    assert not material_matches("Na0.67Ni0.33Mn0.67O2", "Na0.67Fe0.33Mn0.67O2")
    assert not material_matches("Na3V2(PO4)3", "Na3V2(PO4)2F3")


def test_material_matches_keeps_substring_behaviour() -> None:
    assert material_matches("nvp", "Na3V2(PO4)3 (NVP)")
    assert not material_matches("", "Na3V2(PO4)3")


def test_link_query_entities_returns_mention_and_canonical_form() -> None:
    terms = link_query_entities("Na2/3Ni1/3Mn2/3O2", ALIASES)
    assert terms[0] == "Na2/3Ni1/3Mn2/3O2"
    # canonical composition is element-sorted with the fraction resolved
    assert "Mn0.667Na0.667Ni0.333O2" in terms
    assert len(terms) == len(set(term.lower() for term in terms))


def test_vector_linker_picks_nearest_label_above_threshold() -> None:
    vectors = {
        "Na3V2(PO4)3": [1.0, 0.0],
        "NaFePO4": [0.0, 1.0],
        "question": [0.9, 0.1],
    }

    def embed(texts: list[str]) -> list[list[float]]:
        return [vectors.get(text, [0.0, 0.0]) for text in texts]

    linker = VectorMaterialLinker(["Na3V2(PO4)3", "NaFePO4"], embed, threshold=0.8)
    entity = linker.link("question")
    assert entity is not None
    assert entity.level == "vector"
    assert entity.mention == "Na3V2(PO4)3"
    assert entity.family == "polyanion"


def test_vector_linker_returns_none_below_threshold() -> None:
    vectors = {"Na3V2(PO4)3": [1.0, 0.0], "question": [0.0, 1.0]}

    def embed(texts: list[str]) -> list[list[float]]:
        return [vectors.get(text, [0.0, 0.0]) for text in texts]

    linker = VectorMaterialLinker(["Na3V2(PO4)3"], embed, threshold=0.8)
    assert linker.link("question") is None


def test_vector_linker_without_labels_or_query_is_safe() -> None:
    linker = VectorMaterialLinker([], lambda texts: [[0.0] for _ in texts])
    assert linker.link("Na3V2(PO4)3") is None
    linker = VectorMaterialLinker(["Na3V2(PO4)3"], lambda texts: [[1.0] for _ in texts])
    assert linker.link("   ") is None


def test_graph_retrieval_matches_fractional_query_to_decimal_node_label() -> None:
    graph = nx.DiGraph()
    graph.add_node("mat:Na0.67Ni0.33Mn0.67O2", label="Na0.67Ni0.33Mn0.67O2", type="material")
    graph.add_node("prop:capacity", label="capacity", type="property")
    graph.add_edge("mat:Na0.67Ni0.33Mn0.67O2", "prop:capacity", relation="has_property")

    _documents, matched_entities, _summaries = retrieve_from_graph(
        "Na2/3Ni1/3Mn2/3O2 的比容量是多少",
        graph,
        communities={},
        community_summaries={},
    )
    assert "Na0.67Ni0.33Mn0.67O2" in matched_entities


@pytest.mark.parametrize("query", [
    "NVP capacity", "Na2/3Ni1/3Mn2/3O2 capacity", "Na99XeO99 capacity",
    "Na3V2(PO4 capacity", "Na3V2(PO4) capacity", "Na1/0MnO2 capacity",
    "Na₉₉XeO₉₉ capacity", r"\mathrm{Na}_{99}\mathrm{Xe}\mathrm{O}_{99} capacity",
    "Na0.67Ni?MnO2 capacity",
    "NaCl vanadium framework capacity", "LiF vanadium framework capacity", "NaFeO capacity",
    "Na_xMnO2 manganese capacity", "K2MnFe(CN)6 iron framework capacity", "FePO4 iron phosphate capacity",
    "FeO iron framework capacity", "KCl iron framework capacity",
])
def test_explicit_formula_or_alias_never_invokes_vector_fallback(query) -> None:
    def forbidden(texts):
        pytest.fail("an explicit material must not invoke the vector embedder")

    linker = VectorMaterialLinker(["NaFePO4"], forbidden)
    linked = link_query(query, ALIASES, vector_linker=linker)
    assert all(entity.level != "vector" for entity in linked.entities)


@pytest.mark.parametrize("matrix", [
    [], [[1.0, 0.0], [0.0, 1.0]], [[0.0, 0.0]], [[float("nan"), 1.0]],
    [[float("inf"), 1.0]], [["bad", 1.0]], [[True, 1.0]], [[1.0]], None,
])
def test_invalid_matrix_never_produces_candidate(matrix) -> None:
    def embed(texts):
        return matrix if texts == ["NaFePO4"] else [[1.0, 0.0]]

    assert VectorMaterialLinker(["NaFePO4"], embed).link("descriptive query") is None


@pytest.mark.parametrize("query_matrix", [
    [], [[1.0, 0.0], [1.0, 0.0]], [[0.0, 0.0]], [[float("nan"), 1.0]],
    [[float("inf"), 1.0]], [["bad", 1.0]], [[1.0]], None,
])
def test_invalid_query_vector_never_produces_candidate(query_matrix) -> None:
    def embed(texts):
        return [[1.0, 0.0]] if texts == ["NaFePO4"] else query_matrix

    assert VectorMaterialLinker(["NaFePO4"], embed).link("descriptive query") is None


@pytest.mark.parametrize("threshold", [float("nan"), float("inf"), -0.1, 1.1, True, "bad"])
def test_invalid_threshold_does_not_invoke_encoder(threshold) -> None:
    def forbidden(texts):
        pytest.fail("invalid threshold must not invoke encoding")

    assert VectorMaterialLinker(["NaFePO4"], forbidden, threshold=threshold).link("query") is None


def test_vector_errors_and_ties_fail_closed() -> None:
    def broken(texts):
        raise RuntimeError("encoder unavailable")

    assert VectorMaterialLinker(["NaFePO4"], broken).link("query") is None
    assert VectorMaterialLinker(
        ["NaFePO4", "Na3V2(PO4)3"], lambda texts: [[1.0, 0.0] for _ in texts],
    ).link("query") is None
