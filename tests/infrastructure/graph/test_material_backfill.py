"""Tests for the offline material-node hygiene patch."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.graph.material_backfill import (  # noqa: E402
    backfill_materials,
    normalize_formula_text,
    strip_full_cell_suffix,
)


def _material(node_id: str, label: str, **extra) -> dict:
    node = {"_label": "Material", "id": node_id, "label": label, "mentions": []}
    node.update(extra)
    return node


def _measurement(node_id: str, paper_id: str, mention: str, **extra) -> dict:
    node = {
        "_label": "Measurement",
        "id": node_id,
        "paper_id": paper_id,
        "material_mention": mention,
        "property": "specific_capacity",
        "value": 100.0,
    }
    node.update(extra)
    return node


def _edge(material_id: str, measurement_id: str) -> dict:
    return {"source": material_id, "relation": "HAS_MEASUREMENT", "target": measurement_id}


def test_structure_prefix_and_delta_tails_become_parseable() -> None:
    assert normalize_formula_text("P2-Na2/3Ni1/3Mn1/3Ti1/3O2") == "Na2/3Ni1/3Mn1/3Ti1/3O2"
    assert normalize_formula_text("Na0.66Mn0.9Ti0.1O2+δ") == "Na0.66Mn0.9Ti0.1O2"
    assert normalize_formula_text("O3-NaNi1/2Co1/6Sb1/3O2") == "NaNi1/2Co1/6Sb1/3O2"
    assert normalize_formula_text("NaNi0.5Mn0.5O2:B") == "NaNi0.5Mn0.5O2"
    assert normalize_formula_text("Na0.67Mn0.6Fe0.19Ni0.16M0.05O2") == "Na0.67Mn0.6Fe0.19Ni0.16M0.05O2"


def test_full_cell_suffix_is_stripped() -> None:
    assert strip_full_cell_suffix("NNFM-CaTi||HC") == "NNFM-CaTi"
    assert strip_full_cell_suffix("NFM||HC full cell") == "NFM"
    assert strip_full_cell_suffix("NVMP/C||HC") == "NVMP/C"
    assert strip_full_cell_suffix("NNFM-CaTi") == "NNFM-CaTi"


def test_rejected_formula_upgrades_to_formula_resolution() -> None:
    material = _material("m1", "P2-Na2/3Ni1/3Mn1/3Ti1/3O2", resolution="paper_scoped", formula="P2-Na2/3Ni1/3Mn1/3Ti1/3O2")
    nodes = [material, _measurement("x1", "P1", "base")]
    edges = [_edge("m1", "x1")]
    patched_nodes, patched_edges, decisions, stats = backfill_materials(nodes, edges)
    assert stats["formula_upgraded"] == 1
    assert stats["formula_merged"] == 0
    assert stats["formula_still_unparseable"] == 0
    assert patched_nodes[0]["resolution"] == "formula"
    assert patched_nodes[0]["canonical"]
    assert len(patched_nodes) == 2 and len(patched_edges) == 1
    assert decisions[0]["action"] == "upgrade"


def test_rejected_formula_merges_into_canonical_twin() -> None:
    twin = _material(
        "m2",
        "Na2/3Ni1/3Mn1/3Ti1/3O2",
        resolution="formula",
        formula="Na2/3Ni1/3Mn1/3Ti1/3O2",
        canonical="Mn0.333Na0.667Ni0.333O2Ti0.333",
    )
    reject = _material(
        "m1",
        "P2-Na2/3Ni1/3Mn1/3Ti1/3O2",
        resolution="paper_scoped",
        formula="P2-Na2/3Ni1/3Mn1/3Ti1/3O2",
    )
    nodes = [reject, twin, _measurement("x1", "P1", "P2-Na2/3Ni1/3Mn1/3Ti1/3O2")]
    edges = [_edge("m1", "x1")]
    patched_nodes, patched_edges, decisions, stats = backfill_materials(nodes, edges)
    assert stats["formula_merged"] == 1
    assert [node["id"] for node in patched_nodes if node.get("_label") == "Material"] == ["m2"]
    assert patched_edges[0]["source"] == "m2"
    survivor = patched_nodes[0]
    assert "P2-Na2/3Ni1/3Mn1/3Ti1/3O2" in survivor["mentions"]
    assert decisions[0]["action"] == "merge"


def test_full_cell_measurement_adds_alias_to_paper_scoped_node() -> None:
    scoped = _material("m1", "NNFM-CaTi", resolution="paper_scoped")
    nodes = [
        scoped,
        _measurement("x1", "P0131", "NNFM-CaTi"),
        _measurement("x2", "P0131", "NNFM-CaTi||HC"),
    ]
    edges = [_edge("m1", "x1"), _edge("m1", "x2")]
    patched_nodes, _, decisions, stats = backfill_materials(nodes, edges)
    assert stats["full_cell_alias_added"] == 1
    survivor = next(node for node in patched_nodes if node["id"] == "m1")
    assert "NNFM-CaTi||HC" in survivor["mentions"]
    assert decisions[0]["action"] == "alias"


def test_full_cell_alias_is_paper_scoped() -> None:
    formula_node = _material(
        "m9",
        "NaNi1/3Fe1/3Mn1/3O2",
        resolution="formula",
        formula="NaNi1/3Fe1/3Mn1/3O2",
        canonical="c",
    )
    nodes = [
        formula_node,
        _material("m1", "NNFM", resolution="paper_scoped"),
        _measurement("x1", "P0209", "NNFM"),
        _measurement("x2", "P0209", "NNFM||HC full cell"),
    ]
    edges = [_edge("m1", "x1"), _edge("m1", "x2")]
    _, _, _, stats = backfill_materials(nodes, edges)
    assert stats["full_cell_alias_added"] == 1


def test_unparseable_formula_without_fix_stays_untouched() -> None:
    material = _material("m1", "NaxMnO2", resolution="paper_scoped", formula="NaxMnO2")
    nodes = [material, _measurement("x1", "P1", "NaxMnO2")]
    edges = [_edge("m1", "x1")]
    patched_nodes, patched_edges, _, stats = backfill_materials(nodes, edges)
    assert stats["formula_rejected_before"] == 1
    assert stats["formula_still_unparseable"] == 1
    assert stats["formula_upgraded"] == 0
    assert patched_nodes[0]["resolution"] == "paper_scoped"
    assert len(patched_edges) == 1
