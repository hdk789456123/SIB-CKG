from __future__ import annotations

import builtins
import importlib
import sys
from pathlib import Path

import networkx as nx

from backend.infrastructure.graph.builder import build_graph
from backend.infrastructure.graph.loader import load_records
from backend.infrastructure.graph.serializer import export_d3


def _legacy_gateway_class():
    from backend.infrastructure.graph.legacy_gateway import GraphGateway

    return GraphGateway


def test_loader_ignores_blank_and_invalid_jsonl_lines(tmp_path: Path) -> None:
    jsonl_path = tmp_path / "extraction_preview.jsonl"
    jsonl_path.write_text(
        "\n".join(
            [
                "",
                "{\"material\": \"NaFePO4\", \"source_name\": \"Paper A\"}",
                "not-json",
                "[]",
                "{\"material\": \"LiFePO4\"}",
            ]
        ),
        encoding="utf-8",
    )

    records = load_records(jsonl_path)

    assert records == [
        {"material": "NaFePO4", "source_name": "Paper A"},
        {"material": "LiFePO4"},
    ]


def test_builder_and_serializer_keep_material_publication_family_property_semantics() -> None:
    graph = build_graph(
        [
            {
                "material": "NaFePO4",
                "source_name": "Paper A",
                "cathode_family": "Polyanion",
                "synthesis_method": "solid-state",
                "dopant": "Mg",
                "formula": "NaFePO4",
                "page": 3,
                "figure_id": "2",
                "max_capacity_mAh_g": "167",
                "capacity_retention": "95.5",
            },
            {
                "material": "NaFePO4",
                "source": "Paper B",
                "max_capacity_mAh_g": "1,234",
                "voltage_V": "3.2",
            },
        ]
    )

    assert graph.nodes["NaFePO4"]["schema_type"] == "Material"
    assert graph.nodes["publication::Paper A"]["schema_type"] == "Publication"
    assert graph.nodes["publication::Paper A"]["type"] == "source"
    assert graph.nodes["publication::Paper B"]["schema_type"] == "Publication"
    assert graph.nodes["publication::Paper B"]["type"] == "source"
    assert graph.nodes["family::Polyanion"]["schema_type"] == "CathodeFamily"
    assert graph.nodes["dopant::Mg"]["schema_type"] == "Dopant"
    assert graph.nodes["method::solid-state"]["schema_type"] == "Method"
    assert graph["NaFePO4"]["publication::Paper A"]["relation"] == "reported_in"
    assert graph["NaFePO4"]["publication::Paper B"]["relation"] == "reported_in"
    assert graph["NaFePO4"]["family::Polyanion"]["relation"] == "belongs_to_family"
    assert graph["NaFePO4"]["dopant::Mg"]["relation"] == "doped_with"
    assert graph["NaFePO4"]["method::solid-state"]["relation"] == "synthesized_by"
    evidence_node_id = "evidence::publication::Paper A::page=3::figure=2"
    assert graph.nodes[evidence_node_id]["schema_type"] == "Evidence"
    assert graph["NaFePO4"]["element::Na"]["relation"] == "contains_element"
    assert graph["NaFePO4"]["element::Fe"]["relation"] == "contains_element"
    assert not graph.has_node("Paper A")
    assert not graph.has_node("Paper B")
    assert all(attrs.get("schema_type") != "Source" for _, attrs in graph.nodes(data=True))
    assert not graph.has_edge("NaFePO4", "Paper A")
    assert not graph.has_edge("NaFePO4", "Paper B")
    assert any(attrs.get("type") == "source" and attrs.get("schema_type") == "Publication" for _, attrs in graph.nodes(data=True))

    first_property_node = next(
        node_id
        for node_id in graph.nodes
        if node_id.startswith("NaFePO4__max_capacity_mAh_g__") and graph["NaFePO4"][node_id]["value"] == 167.0
    )
    assert graph.nodes[first_property_node]["type"] == "property"
    assert graph["NaFePO4"][first_property_node]["relation"] == "has_property"
    assert graph["NaFePO4"][first_property_node]["value"] == 167.0
    assert graph[first_property_node][evidence_node_id]["relation"] == "has_evidence"

    d3 = export_d3(graph)
    material_node = next(node for node in d3["nodes"] if node["id"] == "NaFePO4")
    assert material_node["color"] == "#4f9cf9"
    assert material_node["degree"] == graph.degree("NaFePO4")


def test_builder_accepts_legacy_extraction_field_aliases() -> None:
    graph = build_graph(
        [
            {
                "material_name": "NaFePO4",
                "formula": "NaFePO4",
                "source_name": "paper-A",
                "best_retention_pct": 91.2,
                "max_cycle_count": 300,
                "max_capacity_mAh_g": 128.5,
            }
        ]
    )

    assert graph.has_node("NaFePO4")
    assert graph.nodes["NaFePO4"]["schema_type"] == "Material"
    assert graph.has_node("publication::paper-A")
    assert graph.nodes["publication::paper-A"]["type"] == "source"
    assert graph["NaFePO4"]["publication::paper-A"]["relation"] == "reported_in"
    assert not graph.has_node("paper-A")

    property_labels = {
        attrs.get("label")
        for _, attrs in graph.nodes(data=True)
        if attrs.get("type") == "property"
    }
    assert "容量(mAh/g): 128.5" in property_labels
    assert "容量保持率: 91.2" in property_labels
    assert "循环次数: 300.0" in property_labels


def test_builder_falls_back_to_formulas_list() -> None:
    graph = build_graph(
        [
            {
                "formulas": ["NaFePO4"],
                "source_name": "paper-formula-list",
            }
        ]
    )

    assert graph.has_node("NaFePO4")
    assert graph.nodes["NaFePO4"]["schema_type"] == "Material"
    assert graph.nodes["NaFePO4"]["label"] == "NaFePO4"
    assert graph.has_edge("NaFePO4", "publication::paper-formula-list")
    assert graph["NaFePO4"]["publication::paper-formula-list"]["relation"] == "reported_in"
    assert graph.nodes["publication::paper-formula-list"]["type"] == "source"


def test_builder_uses_first_formula_from_formulas_list() -> None:
    graph = build_graph(
        [
            {
                "formulas": ["NaFePO4", "NaMnO2"],
                "source_name": "paper-B",
            }
        ]
    )

    assert graph.has_node("NaFePO4")
    assert not graph.has_node("NaMnO2")
    assert graph.nodes["NaFePO4"]["schema_type"] == "Material"
    assert graph.has_edge("NaFePO4", "publication::paper-B")
    assert not graph.has_node("paper-B")
    assert graph.nodes["publication::paper-B"]["type"] == "source"


def test_builder_falls_back_to_cathode_family_identity() -> None:
    graph = build_graph(
        [
            {
                "cathode_family": "layered oxide",
                "source_name": "paper-layered",
                "max_capacity_mAh_g": 160,
            },
            {
                "cathode_family": "prussian blue analog",
                "source_name": "paper-pba",
            },
        ]
    )

    assert graph.nodes["layered oxide"]["schema_type"] == "Material"
    assert graph.nodes["layered oxide"]["label"] == "layered oxide"
    assert graph.nodes["prussian blue analog"]["schema_type"] == "Material"
    assert graph.nodes["prussian blue analog"]["label"] == "prussian blue analog"
    assert graph.has_edge("layered oxide", "publication::paper-layered")
    assert graph["layered oxide"]["publication::paper-layered"]["relation"] == "reported_in"
    assert not graph.has_node("paper-layered")
    assert not any(attrs.get("schema_type") == "Element" for _, attrs in graph.nodes(data=True))

    family_targets = [
        target
        for _, target, attrs in graph.out_edges("layered oxide", data=True)
        if attrs.get("relation") == "belongs_to_family"
    ]
    assert family_targets == ["family::layered oxide"]

    property_labels = {
        attrs.get("label")
        for _, attrs in graph.nodes(data=True)
        if attrs.get("type") == "property"
    }
    assert "容量(mAh/g): 160.0" in property_labels


def test_builder_blank_first_formula_falls_back_to_cathode_family_without_self_loop() -> None:
    graph = build_graph(
        [
            {
                "formulas": ["", "NaFePO4"],
                "cathode_family": "layered oxide",
                "source_name": "paper-blank-formula",
                "max_capacity_mAh_g": 128.5,
            }
        ]
    )

    assert graph.has_node("layered oxide")
    assert not graph.has_node("NaFePO4")
    assert graph.nodes["layered oxide"]["schema_type"] == "Material"
    assert graph.has_edge("layered oxide", "publication::paper-blank-formula")
    assert not graph.has_node("paper-blank-formula")

    family_node = "family::layered oxide"
    assert graph.has_node(family_node)
    assert graph.nodes[family_node]["schema_type"] == "CathodeFamily"
    assert graph.has_edge("layered oxide", family_node)
    assert graph["layered oxide"][family_node]["relation"] == "belongs_to_family"
    assert not graph.has_edge("layered oxide", "layered oxide")


def test_builder_keeps_family_node_distinct_across_records() -> None:
    graph = build_graph(
        [
            {
                "cathode_family": "layered oxide",
                "source_name": "paper-family-only",
            },
            {
                "material_name": "NaFePO4",
                "cathode_family": "layered oxide",
                "source_name": "paper-material",
            },
        ]
    )

    family_nodes = [
        node_id
        for node_id, attrs in graph.nodes(data=True)
        if attrs.get("schema_type") == "CathodeFamily" and attrs.get("label") == "layered oxide"
    ]
    assert family_nodes == ["family::layered oxide"]

    material_targets = [
        target
        for _, target, attrs in graph.out_edges("NaFePO4", data=True)
        if attrs.get("relation") == "belongs_to_family"
    ]
    assert material_targets == family_nodes


def test_builder_keeps_distinct_property_nodes_for_distinct_values() -> None:
    graph = build_graph(
        [
            {
                "material": "NaFePO4",
                "source_name": "Paper A",
                "page": 1,
                "max_capacity_mAh_g": 100,
            },
            {
                "material": "NaFePO4",
                "source_name": "Paper B",
                "page": 2,
                "max_capacity_mAh_g": 120,
            },
        ]
    )

    property_nodes = [
        node_id
        for node_id, attrs in graph.nodes(data=True)
        if attrs.get("type") == "property" and node_id.startswith("NaFePO4__max_capacity_mAh_g__")
    ]
    assert len(property_nodes) == 2
    assert any("100.0" in node_id for node_id in property_nodes)
    assert any("120.0" in node_id for node_id in property_nodes)

    evidence_edges = [
        (src, tgt, attrs.get("relation"))
        for src, tgt, attrs in graph.edges(data=True)
        if src.startswith("NaFePO4__max_capacity_mAh_g__")
    ]
    assert all(relation == "has_evidence" for _, _, relation in evidence_edges)


def test_builder_routes_characterization_method_to_characterized_by() -> None:
    graph = build_graph(
        [
            {
                "material": "NaFePO4",
                "source_name": "Paper C",
                "synthesis_method": "solid-state",
                "characterization_method": "XRD; SEM",
            }
        ]
    )

    assert graph.has_edge("NaFePO4", "method::solid-state")
    assert graph["NaFePO4"]["method::solid-state"]["relation"] == "synthesized_by"
    assert graph.has_edge("NaFePO4", "method::characterization::XRD; SEM")
    assert graph["NaFePO4"]["method::characterization::XRD; SEM"]["relation"] == "characterized_by"
    assert graph.nodes["method::characterization::XRD; SEM"]["schema_type"] == "Method"
    assert graph.nodes["method::solid-state"]["schema_type"] == "Method"


def test_builder_does_not_extract_elements_from_family_only_text() -> None:
    graph = build_graph(
        [
            {
                "cathode_family": "NASICON",
                "source_name": "Family Study",
            }
        ]
    )

    assert graph.has_node("family::NASICON")
    assert graph.nodes["family::NASICON"]["schema_type"] == "CathodeFamily"
    assert not any(attrs.get("schema_type") == "Element" for _, attrs in graph.nodes(data=True))
    assert not any(node_id.startswith("element::") for node_id, _ in graph.nodes(data=True))


def test_builder_supports_cathode_centric_schema_nodes_and_relations() -> None:
    graph = build_graph(
        [
            {
                "material": "Na3V2(PO4)3",
                "source_name": "Cathode Study",
                "cathode_family": "NASICON",
                "synthesis_method": "sol-gel",
                "dopant": "Mg",
                "formula": "Na3V2(PO4)3",
                "page": 7,
                "figure_id": "4",
                "table_id": "1",
                "text": "XRD and SEM evidence",
                "max_capacity_mAh_g": 118,
            }
        ]
    )

    assert graph.nodes["Na3V2(PO4)3"]["schema_type"] == "Material"
    assert graph.nodes["family::NASICON"]["schema_type"] == "CathodeFamily"
    assert graph.nodes["publication::Cathode Study"]["schema_type"] == "Publication"
    assert graph.nodes["method::sol-gel"]["schema_type"] == "Method"
    assert graph.nodes["dopant::Mg"]["schema_type"] == "Dopant"
    assert graph.nodes["element::Na"]["schema_type"] == "Element"
    assert graph.nodes["evidence::publication::Cathode Study::page=7::figure=4::table=1::text=XRD and SEM evidence"]["schema_type"] == "Evidence"
    assert not graph.has_node("Cathode Study")

    relations = {attrs.get("relation") for _, _, attrs in graph.edges(data=True)}
    assert relations.issuperset({"belongs_to_family", "reported_in", "doped_with", "synthesized_by", "has_evidence", "contains_element", "has_property"})


def test_legacy_gateway_import_and_reload_do_not_require_networkx(monkeypatch) -> None:
    original_import = builtins.__import__

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "networkx" or name.startswith("networkx."):
            raise ImportError("networkx blocked for import-time regression test")
        return original_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", guarded_import)

    module_name = "backend.infrastructure.graph.legacy_gateway"
    sys.modules.pop(module_name, None)

    module = importlib.import_module(module_name)
    reloaded = importlib.reload(module)

    assert reloaded is module
    assert hasattr(reloaded, "GraphGateway")


def test_legacy_graph_gateway_caches_graph_data_until_refresh(tmp_path, monkeypatch) -> None:
    calls: list[tuple[str, object]] = []

    def fake_load_records(path: Path) -> list[dict[str, object]]:
        calls.append(("load", path))
        return [{"material": "NaFePO4"}]

    def fake_build_graph(records: list[dict[str, object]]) -> object:
        calls.append(("build", records))
        return {"graph": "obj"}

    def fake_export_d3(graph: object) -> dict[str, object]:
        calls.append(("d3", graph))
        return {"nodes": [], "links": []}

    monkeypatch.setattr("backend.infrastructure.graph.legacy_gateway.load_records", fake_load_records)
    monkeypatch.setattr("backend.infrastructure.graph.legacy_gateway.build_graph", fake_build_graph)
    monkeypatch.setattr("backend.infrastructure.graph.legacy_gateway.export_d3", fake_export_d3)

    project_root = tmp_path / "project"
    gateway = _legacy_gateway_class()(project_root=project_root)
    jsonl_path = project_root / "data/processed/extraction_preview.jsonl"

    first = gateway.get_graph_data(jsonl_path=jsonl_path, refresh=False)
    second = gateway.get_graph_data(jsonl_path=jsonl_path, refresh=False)
    refreshed = gateway.get_graph_data(jsonl_path=jsonl_path, refresh=True)

    assert first == second == refreshed == {"nodes": [], "links": []}
    assert calls == [
        ("load", jsonl_path),
        ("build", [{"material": "NaFePO4"}]),
        ("d3", {"graph": "obj"}),
        ("load", jsonl_path),
        ("build", [{"material": "NaFePO4"}]),
        ("d3", {"graph": "obj"}),
    ]


def test_legacy_graph_gateway_exports_graphml_without_using_data_cache(tmp_path, monkeypatch) -> None:
    calls: list[tuple[str, object]] = []

    def fake_load_records(path: Path) -> list[dict[str, object]]:
        calls.append(("load", path))
        return [{"material": "NaFePO4"}]

    def fake_build_graph(records: list[dict[str, object]]) -> nx.DiGraph:
        calls.append(("build", records))
        graph = nx.DiGraph()
        graph.add_node("NaFePO4")
        return graph

    def fake_export_graphml(graph: nx.DiGraph) -> str:
        calls.append(("graphml", list(graph.nodes)))
        return "<graphml />"

    monkeypatch.setattr("backend.infrastructure.graph.legacy_gateway.load_records", fake_load_records)
    monkeypatch.setattr("backend.infrastructure.graph.legacy_gateway.build_graph", fake_build_graph)
    monkeypatch.setattr("backend.infrastructure.graph.legacy_gateway.export_graphml", fake_export_graphml)

    project_root = tmp_path / "project"
    gateway = _legacy_gateway_class()(project_root=project_root)
    jsonl_path = project_root / "data/processed/extraction_preview.jsonl"

    gateway.get_graph_data(jsonl_path=jsonl_path, refresh=False)
    xml = gateway.export_graphml(jsonl_path=jsonl_path)

    assert xml == "<graphml />"
    assert calls == [
        ("load", jsonl_path),
        ("build", [{"material": "NaFePO4"}]),
        ("load", jsonl_path),
        ("build", [{"material": "NaFePO4"}]),
        ("graphml", ["NaFePO4"]),
    ]


def test_legacy_graph_gateway_refresh_does_not_clear_other_instance_cache(tmp_path, monkeypatch) -> None:
    calls: list[tuple[str, object]] = []

    def fake_load_records(path: Path) -> list[dict[str, object]]:
        calls.append(("load", path))
        return [{"material": "NaFePO4"}]

    def fake_build_graph(records: list[dict[str, object]]) -> object:
        calls.append(("build", records))
        return {"graph": "obj"}

    def fake_export_d3(graph: object) -> dict[str, object]:
        calls.append(("d3", graph))
        return {"nodes": [], "links": []}

    monkeypatch.setattr("backend.infrastructure.graph.legacy_gateway.load_records", fake_load_records)
    monkeypatch.setattr("backend.infrastructure.graph.legacy_gateway.build_graph", fake_build_graph)
    monkeypatch.setattr("backend.infrastructure.graph.legacy_gateway.export_d3", fake_export_d3)

    project_root = tmp_path / "project"
    jsonl_path = project_root / "data/processed/extraction_preview.jsonl"

    gateway_1 = _legacy_gateway_class()(project_root=project_root)
    gateway_2 = _legacy_gateway_class()(project_root=project_root)

    gateway_1.get_graph_data(jsonl_path=jsonl_path, refresh=False)
    gateway_2.get_graph_data(jsonl_path=jsonl_path, refresh=False)
    gateway_1.get_graph_data(jsonl_path=jsonl_path, refresh=True)
    gateway_2.get_graph_data(jsonl_path=jsonl_path, refresh=False)

    assert calls == [
        ("load", jsonl_path),
        ("build", [{"material": "NaFePO4"}]),
        ("d3", {"graph": "obj"}),
        ("load", jsonl_path),
        ("build", [{"material": "NaFePO4"}]),
        ("d3", {"graph": "obj"}),
        ("load", jsonl_path),
        ("build", [{"material": "NaFePO4"}]),
        ("d3", {"graph": "obj"}),
    ]
