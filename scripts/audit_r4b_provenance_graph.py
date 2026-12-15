"""Audit structural safety of an offline, unverified R4b provenance graph."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.graph.formula import parse_formula  # noqa: E402
from backend.infrastructure.graph.ontology import NODE_LABELS, RELATIONSHIPS  # noqa: E402
from backend.infrastructure.graph.r4b_ontology import (  # noqa: E402
    ONTOLOGY_VERSION_R4B,
    R4B_NODE_LABELS,
    R4B_RELATIONSHIPS,
)
from backend.infrastructure.ingestion.llm_extraction.provenance import sample_key  # noqa: E402

GRAPH_VERSION = "v2.1-r4b-provenance"
OBSERVATION_RELATIONS = {
    "MaterialObservation": ("ABOUT_MATERIAL", "OBSERVED_IN", "LOCATED_IN", "ASSOCIATED_WITH_MEASUREMENT"),
    "ControlObservation": (
        "CONTROL_ABOUT_MATERIAL", "CONTROL_OBSERVED_IN", "CONTROL_LOCATED_IN", "CONTROL_ASSOCIATED_WITH_MEASUREMENT"
    ),
}
SCOPED_LABELS = {"Publication", "Material", "Measurement", *R4B_NODE_LABELS}


def _jsonl(path: Path) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"non-object JSONL row: {path}")
    return rows


@lru_cache(maxsize=20000)
def _composition(formula: str) -> dict[str, float] | None:
    parsed = parse_formula(formula)
    return parsed.composition if parsed else None


def _formula_agrees(formula: object, material: dict) -> bool:
    """Detect parseable composition conflicts using the resolver's 0.02 tolerance."""
    if not isinstance(formula, str) or not (composition := _composition(formula)):
        return True
    parent_formula = material.get("formula") or material.get("canonical") or ""
    parent = _composition(parent_formula) if isinstance(parent_formula, str) else None
    return bool(parent and composition.keys() == parent.keys() and all(
        abs(composition[element] - parent[element]) <= 0.0200000001 for element in composition
    ))


def audit_graph(graph_dir: Path) -> dict:
    try:
        stats = json.loads((graph_dir / "kg_stats.json").read_text(encoding="utf-8"))
        node_rows = _jsonl(graph_dir / "nodes.jsonl")
        edge_rows = _jsonl(graph_dir / "edges.jsonl")
        if not isinstance(stats, dict):
            raise ValueError("non-object kg_stats.json")
    except (OSError, ValueError, TypeError) as error:
        return {
            "graph_dir": str(graph_dir), "errors": ["invalid_graph_input"], "input_error": str(error),
            "structural_audit_passed": False, "quality_certified": False,
        }

    anomalies: Counter[str] = Counter()
    nodes = {row["id"]: row for row in node_rows if isinstance(row.get("id"), str)}
    if len(nodes) != len(node_rows):
        anomalies["duplicate_or_missing_node_ids"] += 1
    for field, expected, error in (
        ("version", GRAPH_VERSION, "wrong_graph_version"),
        ("ontology", ONTOLOGY_VERSION_R4B, "wrong_ontology_version"),
        ("r4b_provenance", True, "r4b_schema_gate_not_enabled"),
        ("include_ungrounded", False, "ungrounded_measurement_gate_not_closed"),
        ("recommendation_ready", False, "recommendation_gate_not_closed"),
    ):
        value = stats.get(field)
        if value != expected or isinstance(expected, bool) and value is not expected:
            anomalies[error] += 1

    labels = set(NODE_LABELS) | set(R4B_NODE_LABELS)
    relationships = {**RELATIONSHIPS, **R4B_RELATIONSHIPS}
    relationships.pop("DOPED_WITH", None)
    by_label: dict[str, list[dict]] = defaultdict(list)
    for node in node_rows:
        label, key = node.get("_label"), node.get("_key")
        if (
            not isinstance(label, str) or label not in labels or not isinstance(key, str)
            or not key or node.get("id") != f"{label}:{key}"
        ):
            anomalies["invalid_node_schema"] += 1
            continue
        by_label[label].append(node)
        if label in SCOPED_LABELS and (
            node.get("graph_version") != GRAPH_VERSION or node.get("ontology") != ONTOLOGY_VERSION_R4B
        ):
            anomalies["wrong_node_version_or_ontology"] += 1
        if label == "Measurement" or label in OBSERVATION_RELATIONS:
            mention_field = "material_mention" if label == "Measurement" else "mention"
            paper_id, mention = node.get("paper_id"), node.get(mention_field)
            if (
                not isinstance(paper_id, str) or not paper_id.strip() or not isinstance(mention, str)
                or node.get("sample_key") != sample_key(paper_id, mention)
            ):
                anomalies["invalid_sample_key"] += 1
        if label == "Measurement" and node.get("grounding_status") != "pass":
            anomalies["invalid_measurement_grounding"] += 1

    relation_counts = Counter(str(row.get("relation", "")) for row in edge_rows)
    if relation_counts["DOPED_WITH"]:
        anomalies["unsafe_shared_doped_with_edges_present"] += relation_counts["DOPED_WITH"]
    outgoing: dict[tuple[str, str], list[dict]] = defaultdict(list)
    incoming: dict[tuple[str, str], list[dict]] = defaultdict(list)
    seen_edges: set[tuple[str, str, str]] = set()
    for edge in edge_rows:
        source_id, target_id, relation = edge.get("source"), edge.get("target"), edge.get("relation")
        if not all(isinstance(value, str) for value in (source_id, target_id, relation)):
            anomalies["invalid_edge_schema"] += 1
            continue
        identity = (source_id, relation, target_id)
        if identity in seen_edges:
            anomalies["duplicate_edges"] += 1
        seen_edges.add(identity)
        source, target = nodes.get(source_id), nodes.get(target_id)
        if source is None or target is None:
            anomalies["missing_edge_endpoint"] += 1
            continue
        if relationships.get(relation) != (source.get("_label"), target.get("_label")):
            anomalies["invalid_relationship_schema"] += 1
            continue
        outgoing[(source_id, relation)].append(edge)
        incoming[(target_id, relation)].append(edge)

    def targets(node: dict, relation: str) -> list[dict]:
        return [nodes[edge["target"]] for edge in outgoing[(node["id"], relation)]]

    def unique_parent(node: dict, relation: str) -> dict:
        edges = incoming[(node["id"], relation)]
        return nodes[edges[0]["source"]] if len(edges) == 1 else {}

    measurement_materials = {}
    for measurement in by_label["Measurement"]:
        parent = unique_parent(measurement, "HAS_MEASUREMENT")
        measurement_materials[measurement["id"]] = parent
        if not parent:
            anomalies["measurement_material_cardinality"] += 1
        elif not any(pub.get("_key") == measurement.get("paper_id") for pub in targets(parent, "REPORTED_IN")):
            anomalies["material_publication_chain_incomplete"] += 1
        evidence = targets(measurement, "SUPPORTED_BY")
        if not evidence or any(row.get("paper_id") != measurement.get("paper_id") for row in evidence):
            anomalies["measurement_evidence_chain_incomplete"] += 1
    for evidence in by_label["Evidence"]:
        publications = targets(evidence, "FROM")
        if len(publications) != 1 or publications[0]["_key"] != evidence.get("paper_id"):
            anomalies["evidence_publication_chain_incomplete"] += 1

    observations = by_label["MaterialObservation"]
    controls = by_label["ControlObservation"]
    for observation in observations + controls:
        label = observation["_label"]
        material_relation, publication_relation, locator_relation, association_relation = OBSERVATION_RELATIONS[label]
        materials = targets(observation, material_relation)
        material = materials[0] if len(materials) == 1 else {}
        if not material or observation.get("material_id") != material.get("_key"):
            anomalies["observation_material_cardinality_or_identity"] += 1
        elif not _formula_agrees(observation.get("formula"), material):
            anomalies["observation_formula_material_mismatch"] += 1
        if material and not any(
            pub.get("_key") == observation.get("paper_id") for pub in targets(material, "REPORTED_IN")
        ):
            anomalies["material_publication_chain_incomplete"] += 1
        publications = targets(observation, publication_relation)
        if len(publications) != 1 or publications[0]["_key"] != observation.get("paper_id"):
            anomalies["observation_publication_chain_incomplete"] += 1
        status = observation.get("claim_status")
        allowed = {"candidate_only", "legacy_unverified"} if label == "MaterialObservation" else {"candidate_only"}
        support_field = "dopant_support_status" if label == "MaterialObservation" else "control_support_status"
        if not isinstance(status, str) or status not in allowed or observation.get(support_field) != "not_assessed":
            anomalies["unexpected_observation_claim_or_support_status"] += 1
        if observation.get("grounding_status") not in (None, ""):
            anomalies["unexpected_observation_validation_status"] += 1
        if label == "ControlObservation" and observation.get("control_type") != "explicit_undoped":
            anomalies["unexpected_control_type"] += 1
        match_status = observation.get("source_match_status")
        if not isinstance(match_status, str) or match_status not in {
            "unique_exact", "ambiguous_exact", "not_found", "empty_quote", "unavailable_legacy"
        }:
            anomalies["invalid_source_match_status"] += 1
        if (status == "legacy_unverified") != (match_status == "unavailable_legacy"):
            anomalies["legacy_claim_status_inconsistent"] += 1
        locator_edges = outgoing[(observation["id"], locator_relation)]
        if match_status == "unique_exact":
            if len(locator_edges) != 1:
                anomalies["unique_quote_without_exactly_one_locator_edge"] += 1
            for edge in locator_edges:
                evidence = nodes[edge["target"]]
                chunk_id = observation.get("source_chunk_id")
                input_chunks = observation.get("input_chunk_ids")
                candidate_chunks = observation.get("candidate_chunk_ids")
                quote = observation.get("evidence_quote")
                if (
                    not isinstance(chunk_id, str) or not chunk_id
                    or evidence.get("paper_id") != observation.get("paper_id")
                    or evidence.get("chunk_id") != chunk_id
                    or evidence.get("_key") != f"{observation.get('paper_id')}:{chunk_id}"
                    or not isinstance(input_chunks, list) or chunk_id not in input_chunks
                    or not isinstance(candidate_chunks, list) or chunk_id not in candidate_chunks
                    or edge.get("locator_only") is not True
                    or observation.get("source_modality") != evidence.get("modality")
                    or not isinstance(quote, str) or not quote.strip()
                    or quote not in (evidence.get("quotes") or [])
                ):
                    anomalies["invalid_source_locator_edge"] += 1
        elif locator_edges or observation.get("source_chunk_id"):
            anomalies["nonunique_source_has_locator"] += 1
        for edge in outgoing[(observation["id"], association_relation)]:
            target = nodes[edge["target"]]
            if (
                not observation.get("paper_id") or observation.get("paper_id") != target.get("paper_id")
                or not observation.get("sample_key") or observation.get("sample_key") != target.get("sample_key")
                or edge.get("sample_key_match") is not True
            ):
                anomalies["cross_paper_or_sample_association"] += 1
            if not material or material != measurement_materials.get(target["id"]):
                anomalies["association_material_mismatch"] += 1

    selection = stats.get("source_selection", {})
    sources = selection.get("paper_sources", {}) if isinstance(selection, dict) else {}
    publications = {node["_key"] for node in by_label["Publication"]}
    if not isinstance(selection, dict) or selection.get("corpus_complete") is not True:
        anomalies["incomplete_corpus_selection"] += 1
    if (
        not isinstance(sources, dict) or not sources or set(sources) != publications
        or any(type(selection.get(field)) is not int or selection[field] != len(publications) for field in (
            "selected_papers", "selected_current_papers", "eligible_research_papers"
        ))
    ):
        anomalies["source_selection_count_or_publication_mismatch"] += 1
    recorded = stats.get("statistics", {})
    actual_counts = {
        "nodes": len(node_rows), "edges": len(edge_rows),
        "nodes_by_label": dict(sorted(Counter(str(row.get("_label", "")) for row in node_rows).items())),
        "edges_by_relation": dict(sorted(relation_counts.items())),
    }
    if not isinstance(recorded, dict) or any(recorded.get(key) != value for key, value in actual_counts.items()):
        anomalies["recorded_graph_statistics_mismatch"] += 1

    return {
        "graph_dir": str(graph_dir), "graph_version": stats.get("version"), "ontology": stats.get("ontology"),
        "selected_papers": selection.get("selected_papers") if isinstance(selection, dict) else None,
        "corpus_complete": selection.get("corpus_complete") if isinstance(selection, dict) else None,
        "material_observations": len(observations),
        "material_claim_statuses": dict(Counter(str(row.get("claim_status", "")) for row in observations)),
        "control_observations": len(controls),
        "control_claim_statuses": dict(Counter(str(row.get("claim_status", "")) for row in controls)),
        "relation_counts": dict(sorted(relation_counts.items())),
        "direct_doped_with_edges": relation_counts["DOPED_WITH"],
        "sample_association_errors": anomalies["cross_paper_or_sample_association"],
        "source_locator_errors": anomalies["invalid_source_locator_edge"],
        "unique_quote_missing_locator_edges": anomalies["unique_quote_without_exactly_one_locator_edge"],
        "recommendation_ready": stats.get("recommendation_ready"),
        "anomaly_counts": dict(sorted((key, count) for key, count in anomalies.items() if count)),
        "errors": sorted(key for key, count in anomalies.items() if count),
        "structural_audit_passed": not any(anomalies.values()), "quality_certified": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph-dir", type=Path, default=PROJECT_ROOT / "data/kg/v2.1-r4b-provenance")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)
    graph_dir = args.graph_dir if args.graph_dir.is_absolute() else PROJECT_ROOT / args.graph_dir
    if not graph_dir.is_dir():
        parser.error(f"graph directory does not exist: {graph_dir}")
    report = audit_graph(graph_dir)
    output = args.output or graph_dir / "r4b_provenance_audit.json"
    if not output.is_absolute():
        output = PROJECT_ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["structural_audit_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
