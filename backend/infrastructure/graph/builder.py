from __future__ import annotations

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import networkx as nx


_NODE_COLORS = {
    "material": "#4f9cf9",
    "property": "#f97316",
    "publication": "#22c55e",
    "source": "#22c55e",
    "family": "#a855f7",
    "evidence": "#ef4444",
    "method": "#14b8a6",
    "element": "#eab308",
    "dopant": "#ec4899",
}

_PROPERTY_FIELDS = [
    (("max_capacity_mAh_g", "capacity_mAh_g"), "容量(mAh/g)"),
    (("avg_capacity_mAh_g",), "平均容量"),
    (("cycle_count", "max_cycle_count"), "循环次数"),
    (("capacity_retention", "retention_pct", "best_retention_pct"), "容量保持率"),
    (("voltage_V",), "电压(V)"),
    (("coulombic_efficiency",), "库伦效率"),
]

_ELEMENT_PATTERN = re.compile(r"[A-Z][a-z]?")


def _first_value(record: dict[str, Any], *fields: str) -> Any:
    for field in fields:
        value = record.get(field)
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        return value
    return None


def _first_sequence_value(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip() or None
    if not isinstance(value, (list, tuple)) or not value:
        return None
    item = value[0]
    if item is None:
        return None
    if isinstance(item, str):
        return item.strip() or None
    return item


def _text_value(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    if isinstance(value, (list, tuple)):
        return _text_value(_first_sequence_value(value))
    cleaned = str(value).strip()
    return cleaned or None


def _looks_formula_like(text: str) -> bool:
    compact = text.strip()
    if not compact or " " in compact:
        return False
    if compact.isupper() and not any(ch.isdigit() for ch in compact):
        return False
    if any(ch.isdigit() for ch in compact) or any(ch in "()" for ch in compact):
        return True
    return bool(re.fullmatch(r"(?:[A-Z][a-z]?(?:[A-Z][a-z]?)*)", compact))


def _ensure_node(
    graph: nx.DiGraph,
    node_id: str,
    *,
    label: str,
    schema_type: str,
    node_type: str,
) -> None:
    if graph.has_node(node_id):
        return
    graph.add_node(
        node_id,
        type=node_type,
        schema_type=schema_type,
        label=label,
        color=_NODE_COLORS[node_type],
    )


def _material_identity(record: dict[str, Any]) -> tuple[str, str] | None:
    material = _text_value(_first_value(record, "material", "material_name", "compound", "formula"))
    if material is not None:
        return material, material

    formula = _text_value(_first_sequence_value(record.get("formulas")))
    if formula is not None:
        return formula, formula

    family = _text_value(_first_value(record, "cathode_family"))
    if family is not None:
        return family, family

    return None


def _publication_identity(record: dict[str, Any]) -> tuple[str, str] | None:
    source = _text_value(_first_value(record, "source_name", "source"))
    if source is None:
        return None
    return f"publication::{source}", source


def _family_identity(record: dict[str, Any]) -> tuple[str, str] | None:
    family = _text_value(_first_value(record, "cathode_family"))
    if family is None:
        return None
    return f"family::{family}", family


def _method_identity(record: dict[str, Any]) -> tuple[str, str] | None:
    method = _text_value(_first_value(record, "synthesis_method", "synthesis"))
    if method is None:
        return None
    return f"method::{method}", method


def _characterization_method_identity(record: dict[str, Any]) -> tuple[str, str] | None:
    method = _text_value(_first_value(record, "characterization_method", "characterisation_method"))
    if method is None:
        return None
    return f"method::characterization::{method}", method


def _dopant_identity(record: dict[str, Any]) -> tuple[str, str] | None:
    dopant = _text_value(_first_value(record, "dopant", "dopants", "dopant_element"))
    if dopant is None:
        return None
    return f"dopant::{dopant}", dopant


def _evidence_identity(record: dict[str, Any], publication_node_id: str | None) -> tuple[str, str] | None:
    parts: list[str] = []
    if publication_node_id is not None:
        parts.append(publication_node_id)

    for field_name, key in (
        ("page", "page"),
        ("figure_id", "figure"),
        ("table_id", "table"),
        ("text", "text"),
    ):
        value = _text_value(_first_value(record, field_name))
        if value is not None:
            parts.append(f"{key}={value}")

    if not parts:
        return None

    evidence_id = "evidence::" + "::".join(parts)
    label = "Evidence"
    return evidence_id, label


def _extract_element_symbols(record: dict[str, Any], material_label: str) -> list[str]:
    source_text = _text_value(_first_value(record, "formula", "compound"))
    if source_text is None:
        formulas = _first_sequence_value(record.get("formulas"))
        source_text = _text_value(formulas)
    if source_text is None and _looks_formula_like(material_label):
        source_text = material_label

    if source_text is None or not _looks_formula_like(source_text):
        return []

    symbols: list[str] = []
    for match in _ELEMENT_PATTERN.findall(source_text):
        if match not in symbols:
            symbols.append(match)
    return symbols


def _property_node_id(material: str, field: str, value: float, evidence_node_id: str | None) -> str:
    value_fragment = str(value).replace(" ", "")
    if evidence_node_id is None:
        return f"{material}__{field}__{value_fragment}"
    return f"{material}__{field}__{value_fragment}__{evidence_node_id}"


def _add_edge(graph: nx.DiGraph, source: str, target: str, relation: str, **attrs: Any) -> None:
    if graph.has_edge(source, target):
        return
    graph.add_edge(source, target, relation=relation, **attrs)


def build_graph(records: Iterable[dict[str, Any]]) -> nx.DiGraph:
    try:
        import networkx as nx
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("networkx is required for knowledge graph. pip install networkx") from exc

    graph = nx.DiGraph()

    for record in records:
        material_identity = _material_identity(record)
        if not material_identity:
            continue
        material, material_label = material_identity

        _ensure_node(
            graph,
            material,
            label=material_label,
            schema_type="Material",
            node_type="material",
        )

        publication_identity = _publication_identity(record)
        publication_node_id: str | None = None
        if publication_identity is not None:
            publication_node_id, publication_label = publication_identity
            _ensure_node(
                graph,
                publication_node_id,
                label=publication_label,
                schema_type="Publication",
                node_type="source",
            )
            _add_edge(graph, material, publication_node_id, "reported_in")

        family_identity = _family_identity(record)
        if family_identity is not None:
            family_node_id, family_label = family_identity
            _ensure_node(
                graph,
                family_node_id,
                label=family_label,
                schema_type="CathodeFamily",
                node_type="family",
            )
            _add_edge(graph, material, family_node_id, "belongs_to_family")

        method_identity = _method_identity(record)
        if method_identity is not None:
            method_node_id, method_label = method_identity
            _ensure_node(
                graph,
                method_node_id,
                label=method_label,
                schema_type="Method",
                node_type="method",
            )
            _add_edge(graph, material, method_node_id, "synthesized_by")

        characterization_identity = _characterization_method_identity(record)
        if characterization_identity is not None:
            characterization_node_id, characterization_label = characterization_identity
            _ensure_node(
                graph,
                characterization_node_id,
                label=characterization_label,
                schema_type="Method",
                node_type="method",
            )
            _add_edge(graph, material, characterization_node_id, "characterized_by")

        dopant_identity = _dopant_identity(record)
        if dopant_identity is not None:
            dopant_node_id, dopant_label = dopant_identity
            _ensure_node(
                graph,
                dopant_node_id,
                label=dopant_label,
                schema_type="Dopant",
                node_type="dopant",
            )
            _add_edge(graph, material, dopant_node_id, "doped_with")

        evidence_identity = _evidence_identity(record, publication_node_id)
        evidence_node_id: str | None = None
        if evidence_identity is not None:
            evidence_node_id, evidence_label = evidence_identity
            _ensure_node(
                graph,
                evidence_node_id,
                label=evidence_label,
                schema_type="Evidence",
                node_type="evidence",
            )
            if publication_node_id is not None:
                _add_edge(graph, publication_node_id, evidence_node_id, "has_evidence")

        for field_aliases, label in _PROPERTY_FIELDS:
            field = field_aliases[0]
            value = _first_value(record, *field_aliases)
            if value is None:
                continue
            try:
                num = float(str(value).replace(",", ""))
            except ValueError:
                continue
            prop_node_id = _property_node_id(material, field, num, evidence_node_id)
            prop_label = f"{label}: {num}"
            _ensure_node(
                graph,
                prop_node_id,
                label=prop_label,
                schema_type="Property",
                node_type="property",
            )
            _add_edge(
                graph,
                material,
                prop_node_id,
                "has_property",
                field=field,
                value=num,
            )
            if evidence_node_id is not None:
                _add_edge(graph, prop_node_id, evidence_node_id, "has_evidence")

        for element_symbol in _extract_element_symbols(record, material_label):
            element_node_id = f"element::{element_symbol}"
            _ensure_node(
                graph,
                element_node_id,
                label=element_symbol,
                schema_type="Element",
                node_type="element",
            )
            _add_edge(graph, material, element_node_id, "contains_element")

    return graph
