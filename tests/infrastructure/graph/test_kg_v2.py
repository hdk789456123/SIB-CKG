from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx
import pytest

from backend.infrastructure.graph.entity_resolution import (
    AliasTable,
    EntityResolver,
    family_from_composition,
)
from backend.infrastructure.graph.formula import parse_formula
from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder
from backend.infrastructure.graph.kg_store import (
    Neo4jGraphStore,
    _graphml_safe,
    graph_statistics,
    to_networkx,
    write_graph_files,
)
from backend.infrastructure.graph.ontology import CONSTRAINTS, schema_description
from backend.infrastructure.graph.r4b_ontology import ONTOLOGY_VERSION_R4B
from backend.infrastructure.ingestion.llm_extraction.provenance import sample_key
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    ControlObservationRecord,
    MaterialObservationRecord,
    MaterialRecord,
    MeasurementRecord,
)


@pytest.mark.parametrize(
    ("formula", "family"),
    [
        ("Na0.67Ni0.33Mn0.67O2", "layered_oxide"),
        ("NaNi0.33Fe0.33Mn0.33O2", "layered_oxide"),
        ("Na0.67Mg0.1Zn0.1Mn0.8O2", "layered_oxide"),
        ("Na3V2(PO4)3", "polyanion"),
        ("Na4Fe3(PO4)2P2O7", "polyanion"),
        ("Na2Fe2(SO4)3", "polyanion"),
        ("Na2MnFe(CN)6", "pba"),
        ("Na2MnFe(CN)6·2H2O", "pba"),
        ("Na0.44MnO2", "other_oxide"),
        ("LiCoO2", "other"),
    ],
)
def test_family_from_composition(formula: str, family: str) -> None:
    parsed = parse_formula(formula)
    assert parsed is not None
    assert family_from_composition(parsed.composition) == family


def test_resolver_levels(tmp_path: Path) -> None:
    alias_file = tmp_path / "aliases.csv"
    alias_file.write_text("alias,formula\nNVP,Na3V2(PO4)3\n", encoding="utf-8")
    resolver = EntityResolver(AliasTable.load(alias_file))
    by_formula = resolver.resolve(paper_id="P1", mention="sample", formula="Na3V2(PO4)3/C")
    by_alias = resolver.resolve(paper_id="P2", mention="NVP")
    scoped_a = resolver.resolve(paper_id="P1", mention="Sample A")
    scoped_b = resolver.resolve(paper_id="P2", mention="Sample A")
    assert by_formula.material_id == by_alias.material_id  # same composition across papers
    assert by_formula.composite == ("C",) and by_alias.resolution == "alias"
    assert scoped_a.material_id != scoped_b.material_id  # never merge unresolved names across papers
    assert resolver.stats == {"alias": 1, "formula": 1, "paper_scoped": 2, "family_conflict": 0}


def test_resolver_flags_family_conflict() -> None:
    resolver = EntityResolver()
    resolver.resolve(paper_id="P1", mention="x", formula="Na3V2(PO4)3", family_hint="layered_oxide")
    assert resolver.stats["family_conflict"] == 1


def _measurement(**kwargs: object) -> MeasurementRecord:
    base: dict[str, object] = {
        "paper_id": "P1",
        "material_mention": "NNMO",
        "formula": "Na2/3Ni1/3Mn2/3O2",
        "property": "specific_capacity",
        "value": 130.0,
        "unit": "mAh/g",
        "c_rate": 0.1,
        "voltage_low_V": 2.0,
        "voltage_high_V": 4.3,
        "grounding_status": "pass",
        "evidence_quote": "delivers 130 mAh/g at 0.1C",
        "chunk_id": "abc",
    }
    base.update(kwargs)
    return MeasurementRecord.model_validate(base)


def test_builder_reifies_measurements_and_merges_materials_across_papers() -> None:
    builder = KnowledgeGraphBuilder()
    builder.add_measurement(_measurement())
    builder.add_measurement(_measurement(paper_id="P2", material_mention="P2-NNM", formula="Na0.67Ni0.33Mn0.67O2", value=125.0))
    builder.add_measurement(_measurement(value=999.0, grounding_status="fail"))
    builder.add_material_record(
        MaterialRecord(paper_id="P1", mention="NNMO", formula="Na2/3Ni1/3Mn2/3O2", dopants="Ti;bad", synthesis_method="Solid-state reaction")
    )
    graph = builder.graph
    labels = graph.count_by_label()
    assert labels["Material"] == 1 and labels["Measurement"] == 2 and labels["Publication"] == 2
    measurement = next(n for n in graph.nodes.values() if n["_label"] == "Measurement" and n["value"] == 130.0)
    assert (measurement["c_rate"], measurement["voltage_high_V"]) == (0.1, 4.3)
    assert graph.stats["measurements_skipped_ungrounded"] == 1
    relations = graph.count_by_relation()
    assert relations["REPORTED_IN"] == 2 and relations["DOPED_WITH"] == 1 and relations["SYNTHESIZED_BY"] == 1
    summary = builder.resolution_summary()
    assert summary["materials_in_multiple_papers"] == 1
    assert summary["families"] == {"layered_oxide": 1}


def test_r4b_observations_are_paper_scoped_and_never_become_verified_dopant_edges() -> None:
    builder = KnowledgeGraphBuilder(
        graph_version="v2.1-r4b-provenance",
        include_legacy_dopant_edges=False,
        sample_scoped_measurements=True,
    )
    for paper_id in ("P1", "P2"):
        builder.add_material_record(
            MaterialRecord(paper_id=paper_id, mention="NNMO", formula="Na0.67Ni0.33Mn0.67O2", dopants="Mg")
        )
        builder.add_measurement(_measurement(paper_id=paper_id, material_mention="NNMO"))
        builder.add_material_observation(
            MaterialObservationRecord(
                observation_id=f"obs-{paper_id}", paper_id=paper_id,
                sample_key=sample_key(paper_id, "NNMO"), mention="NNMO",
                formula="Na0.67Ni0.33Mn0.67O2", family="layered_oxide", proposed_dopants=["Mg"],
                evidence_quote="NNMO was modified with Mg.", source_match_status="unavailable_legacy",
                claim_status="legacy_unverified", source="legacy",
            )
        )

    labels = builder.graph.count_by_label()
    assert builder.ontology_version == ONTOLOGY_VERSION_R4B
    assert labels["Material"] == 1  # canonical composition may still be shared
    assert labels["MaterialObservation"] == 2
    assert labels["Measurement"] == 2  # observations do not cross-link same-composition samples
    assert "DOPED_WITH" not in builder.graph.count_by_relation()
    assert builder.graph.count_by_relation()["PROPOSED_DOPANT"] == 2
    assert builder.graph.count_by_relation()["ASSOCIATED_WITH_MEASUREMENT"] == 2
    for node in builder.graph.nodes.values():
        if node["_label"] == "MaterialObservation":
            assert node["claim_status"] == "legacy_unverified"
            assert node["dopant_support_status"] == "not_assessed"


def test_r4b_explicit_control_candidate_uses_its_own_observation_node() -> None:
    mention = "pristine NNMO"
    key = sample_key("P1", mention)
    builder = KnowledgeGraphBuilder(
        graph_version="v2.1-r4b-provenance",
        include_legacy_dopant_edges=False,
        sample_scoped_measurements=True,
    )
    builder.add_control_observation(
        ControlObservationRecord(
            observation_id="control-1", paper_id="P1", sample_key=key, mention=mention,
            formula="Na0.67Ni0.33Mn0.67O2", control_type="explicit_undoped",
            evidence_quote="Pristine NNMO was used as the undoped control.",
            source_match_status="unique_exact", source_chunk_id="chunk-1", source_modality="text",
            candidate_chunk_ids=["chunk-1"], input_chunk_ids=["chunk-1"],
            claim_status="candidate_only", control_support_status="not_assessed",
        )
    )
    node = builder.graph.nodes["ControlObservation:control-1"]
    assert node["control_type"] == "explicit_undoped"
    assert node["claim_status"] == "candidate_only"
    assert node["control_support_status"] == "not_assessed"
    assert builder.graph.count_by_relation()["CONTROL_LOCATED_IN"] == 1
    assert builder.graph.count_by_relation()["CONTROL_ABOUT_MATERIAL"] == 1


def test_include_ungrounded_for_ablation() -> None:
    builder = KnowledgeGraphBuilder(include_ungrounded=True)
    builder.add_measurement(_measurement(grounding_status="fail"))
    assert builder.graph.count_by_label()["Measurement"] == 1


def test_statistics_and_files(tmp_path: Path) -> None:
    builder = KnowledgeGraphBuilder()
    builder.add_measurement(_measurement())
    stats = graph_statistics(builder.graph)
    assert stats["connected_components"] == 1
    assert stats["measurements_with_conditions_share"] == 1.0
    paths = write_graph_files(builder.graph, tmp_path)
    assert paths["graphml"].exists()
    first = json.loads(paths["nodes"].read_text().splitlines()[0])
    assert "id" in first and "_label" in first
    assert to_networkx(builder.graph).number_of_edges() == stats["edges"]


def test_graphml_replaces_xml_illegal_controls_but_preserves_raw_jsonl_and_non_bmp(tmp_path: Path) -> None:
    quote = "Na cathode\x00 delivers\x0b 130\x0c mAh/g\x1f \ufffe\uffff; 图🧪𠀀\t\n\r"
    expected = "Na cathode\ufffd delivers\ufffd 130\ufffd mAh/g\ufffd \ufffd\ufffd; 图🧪𠀀\t\n\r"
    builder = KnowledgeGraphBuilder()
    builder.add_measurement(_measurement(evidence_quote=quote))
    evidence_id = next(key for key, node in builder.graph.nodes.items() if node["_label"] == "Evidence")
    builder.graph.nodes[evidence_id]["nested"] = {"label\x00": [quote, {"tuple": (quote,)}]}
    paths = write_graph_files(builder.graph, tmp_path)
    loaded = nx.read_graphml(paths["graphml"], force_multigraph=True)
    assert loaded.number_of_nodes() == len(builder.graph.nodes)
    assert loaded.number_of_edges() == len(builder.graph.edges)
    assert json.loads(loaded.nodes[evidence_id]["quotes"]) == [expected]
    nested = json.loads(loaded.nodes[evidence_id]["nested"])
    assert nested["label\ufffd"] == [expected, {"tuple": [expected]}]
    assert any(props.get("quote") == expected for _, _, props in loaded.edges(data=True))
    nodes = [json.loads(line) for line in paths["nodes"].read_text().splitlines()]
    original_evidence = next(row for row in nodes if row["id"] == evidence_id)
    assert original_evidence["quotes"] == [quote]
    assert original_evidence["nested"]["label\x00"][0] == quote
    assert builder.graph.nodes[evidence_id]["quotes"] == [quote]
    edges = [json.loads(line) for line in paths["edges"].read_text().splitlines()]
    assert any(row.get("quote") == quote for row in edges)


def test_graphml_sanitizer_obeys_xml10_char_ranges() -> None:
    assert _graphml_safe("\ud800\udfff\x00") == "\ufffd\ufffd\ufffd"
    assert _graphml_safe("\t\n\r中\U00010000\U0010ffff") == "\t\n\r中\U00010000\U0010ffff"


class _FakeSession:
    def __init__(self, log: list[tuple[str, dict[str, Any]]]) -> None:
        self.log = log

    def __enter__(self) -> _FakeSession:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def run(self, query: str, **params: Any) -> None:
        self.log.append((query, params))


class _FakeDriver:
    def __init__(self) -> None:
        self.log: list[tuple[str, dict[str, Any]]] = []

    def session(self, **kwargs: Any) -> _FakeSession:
        return _FakeSession(self.log)

    def close(self) -> None:
        return None


def test_neo4j_loader_is_idempotent_merge_with_constraints() -> None:
    builder = KnowledgeGraphBuilder()
    builder.add_measurement(_measurement())
    driver = _FakeDriver()
    counts = Neo4jGraphStore(driver=driver).load(builder.graph, batch_size=2)
    queries = [query for query, _ in driver.log]
    assert queries[: len(CONSTRAINTS)] == list(CONSTRAINTS)
    data_queries = queries[len(CONSTRAINTS) :]
    assert all("MERGE" in query and "CREATE (" not in query for query in data_queries)
    assert counts == {"nodes": len(builder.graph.nodes), "edges": len(builder.graph.edges)}


def test_schema_description_lists_measurement_conditions() -> None:
    text = schema_description()
    assert "HAS_MEASUREMENT" in text and "current_density_mA_g" in text


def test_r4b_preserves_punctuation_case_and_empty_sample_identity() -> None:
    builder = KnowledgeGraphBuilder(graph_version="v2.1-r4b-provenance")
    for label in ("Sample-A", "SampleA", "sampleA", ""):
        builder.add_measurement(_measurement(material_mention=label))
    assert builder.graph.count_by_label()["Measurement"] == 4
    for index, label in enumerate(("Sample-A", "SampleA", "sampleA", "")):
        builder.add_material_observation(MaterialObservationRecord(
            observation_id=f"obs-{index}", paper_id="P1", sample_key=sample_key("P1", label),
            mention=label, formula="Na2/3Ni1/3Mn2/3O2", source_match_status="not_found",
        ))
    associations = [e for e in builder.graph.edges if e[1] == "ASSOCIATED_WITH_MEASUREMENT"]
    assert len(associations) == 3
    assert not any(e[0] == "MaterialObservation:obs-3" for e in associations)


def test_r4b_formula_conflict_does_not_associate_measurements() -> None:
    builder = KnowledgeGraphBuilder(graph_version="v2.1-r4b-provenance")
    builder.add_measurement(_measurement(material_mention="x = 1.0", formula="Na4VFe(PO4)3"))
    builder.add_material_observation(MaterialObservationRecord(
        observation_id="conflicting", paper_id="P1", sample_key=sample_key("P1", "x = 1.0"),
        mention="x = 1.0", formula="Na3VFe(PO4)3", source_match_status="not_found",
    ))
    assert "ASSOCIATED_WITH_MEASUREMENT" not in builder.graph.count_by_relation()
    assert builder.graph.stats["observation_measurement_formula_conflicts"] == 1
    material = builder.graph.nodes["MaterialObservation:conflicting"]["material_id"]
    assert "Na3" in material


def test_r4b_rejects_forged_sample_keys_and_incompatible_builder_modes() -> None:
    builder = KnowledgeGraphBuilder(graph_version="v2.1-r4b-provenance")
    bad = MaterialObservationRecord(
        observation_id="forged", paper_id="P1", sample_key=sample_key("P2", "A"),
        mention="A", source_match_status="not_found",
    )
    with pytest.raises(ValueError, match="sample_key"):
        builder.add_material_observation(bad)
    with pytest.raises(ValueError, match="separate R4b ontology"):
        KnowledgeGraphBuilder().add_material_observation(bad)
    with pytest.raises(ValueError, match="forbids shared dopant"):
        KnowledgeGraphBuilder(graph_version="v2.1-r4b-provenance", include_legacy_dopant_edges=True)


def test_r4b_preserves_non_ascii_method_names_without_empty_ids() -> None:
    builder = KnowledgeGraphBuilder(graph_version="v2.1-r4b-provenance")
    for index, name in enumerate(("高温固相法", "溶胶凝胶法")):
        builder.add_material_record(MaterialRecord(
            paper_id="P1", mention=f"A{index}", formula="Na3V2(PO4)3", synthesis_method=name,
        ))
    methods = [node for node in builder.graph.nodes.values() if node["_label"] == "Method"]
    assert len(methods) == 2
    assert all(node["_key"] for node in methods)
    assert {node["name"] for node in methods} == {"高温固相法", "溶胶凝胶法"}
