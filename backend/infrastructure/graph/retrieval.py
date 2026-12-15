from __future__ import annotations

import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from langchain_core.documents import Document

from backend.domain.cathode_taxonomy import CATHODE_FAMILY_ALIASES
from backend.infrastructure.graph.builder import build_graph
from backend.infrastructure.graph.entity_linking import link_query_entities, material_matches
from backend.infrastructure.graph.loader import load_records

if TYPE_CHECKING:
    import networkx as nx

logger = logging.getLogger(__name__)

try:
    import networkx as nx
except ImportError:  # pragma: no cover
    nx = None  # type: ignore[assignment]


_FORMULA_RE = re.compile(
    r"\b(?:Na|Li|Mn|Fe|Ni|Co|V|Ti|P|O|F|C|Al|Mg|Cu|Zn|Cr|K|Ca|Ba|Sr|Zr|Nb|Mo|W|S|Se|Te|Bi|Sb|Sn|Pb|In|Ga|Si|Ge|B|N|H)"
    r"[A-Za-z0-9.\-+()]*(?:\d)",
    re.IGNORECASE,
)
_MATERIAL_KEYWORDS_RE = re.compile(
    r"(layered oxide|prussian blue|pba|nasicon|polyanion|olivine|spinel|perovskite"
    r"|层状氧化物|普鲁士蓝|磷酸盐|聚阴离子|尖晶石|钙钛矿)",
    re.IGNORECASE,
)

_FAMILY_ALIAS_LOOKUP: dict[str, set[str]] = {
    canonical.lower(): {canonical.lower(), *(alias.lower() for alias in aliases)}
    for canonical, aliases in CATHODE_FAMILY_ALIASES.items()
}


def detect_communities(
    graph: nx.DiGraph,
    algorithm: str = "louvain",
) -> dict[int, list[str]]:
    if nx is None or graph.number_of_nodes() == 0:
        return {}

    undirected = graph.to_undirected()

    if algorithm == "leiden":
        try:
            import igraph as ig  # type: ignore[import]
            import leidenalg  # type: ignore[import]

            mapping = {node: index for index, node in enumerate(undirected.nodes())}
            reverse_mapping = {index: node for node, index in mapping.items()}
            ig_graph = ig.Graph(
                n=len(mapping),
                edges=[(mapping[source], mapping[target]) for source, target in undirected.edges()],
            )
            partition = leidenalg.find_partition(ig_graph, leidenalg.ModularityVertexPartition)
            return {
                community_id: [reverse_mapping[member] for member in members]
                for community_id, members in enumerate(partition)
            }
        except ImportError:
            logger.warning("leidenalg unavailable; falling back to Louvain")
            algorithm = "louvain"

    try:
        from networkx.algorithms.community import louvain_communities

        partitions = louvain_communities(undirected, seed=42)
        return {community_id: list(members) for community_id, members in enumerate(partitions)}
    except Exception as exc:
        logger.warning("Graph community detection failed", exc_info=exc)
        return {}


def generate_community_summaries(
    graph: nx.DiGraph,
    communities: dict[int, list[str]],
) -> dict[int, str]:
    summaries: dict[int, str] = {}

    for community_id, members in communities.items():
        materials: list[str] = []
        properties: list[str] = []
        evidence_items: list[str] = []
        families: list[str] = []

        for node_id in members:
            if not graph.has_node(node_id):
                continue
            node = graph.nodes[node_id]
            node_type = node.get("type", "")
            schema_type = str(node.get("schema_type", "")).lower()
            label = str(node.get("label", node_id))
            if node_type == "material":
                materials.append(label)
            elif node_type == "property":
                properties.append(label)
            elif node_type == "family":
                families.append(label)
            elif node_type == "evidence" or node_type == "source" or schema_type == "publication":
                evidence_items.append(label)

        if not materials:
            continue

        material_block = ", ".join(materials[:5])
        family_block = ", ".join(families[:3]) if families else "暂无体系"
        property_block = "；".join(properties[:4]) if properties else "暂无性能数据"
        evidence_block = "；".join(evidence_items[:4]) if evidence_items else "暂无证据"
        summaries[community_id] = (
            f"社区 #{community_id}: 材料 [{material_block}]；"
            f"体系 [{family_block}]；"
            f"性能 [{property_block}]；"
            f"证据 [{evidence_block}]"
        )

    return summaries


def extract_query_entities(query: str) -> list[str]:
    entities: list[str] = []
    lowered_query = query.lower()

    for match in _FORMULA_RE.finditer(query):
        entities.append(match.group())

    for canonical, aliases in CATHODE_FAMILY_ALIASES.items():
        family_terms = (canonical, *aliases)
        matched_alias = next((term for term in family_terms if term.lower() in lowered_query), None)
        if matched_alias is None:
            continue
        entities.append(canonical)
        if matched_alias.lower() != canonical.lower():
            entities.append(matched_alias)

    for match in _MATERIAL_KEYWORDS_RE.finditer(query):
        entities.append(match.group().lower())

    return list(dict.fromkeys(entities))


def _family_match_terms(query_entities: list[str]) -> set[str]:
    lowered_entities = {entity.lower() for entity in query_entities if isinstance(entity, str)}
    match_terms: set[str] = set()
    for _canonical, terms in _FAMILY_ALIAS_LOOKUP.items():
        if lowered_entities & terms:
            match_terms.update(terms)
    return match_terms


def _node_semantic_type(node: dict[str, object]) -> str:
    node_type = str(node.get("type", "")).lower()
    schema_type = str(node.get("schema_type", "")).lower()
    if node_type in {"source", "publication"} or schema_type == "publication":
        return "source"
    if node_type in {"material", "property", "family", "evidence", "method", "element", "dopant"}:
        return node_type
    if schema_type == "evidence":
        return "evidence"
    if schema_type == "material":
        return "material"
    if schema_type == "property":
        return "property"
    if schema_type == "cathodefamily":
        return "family"
    return node_type or schema_type


def _node_label_text(graph: nx.DiGraph, node_id: str) -> str:
    return str(graph.nodes[node_id].get("label", node_id))


def _node_matches_query(
    graph: nx.DiGraph,
    node_id: str,
    *,
    query_lower: str,
    query_entities: list[str],
    family_match_terms: set[str],
) -> bool:
    node = graph.nodes[node_id]
    raw_label = _node_label_text(graph, node_id)
    node_label = raw_label.lower()
    node_type = _node_semantic_type(node)

    if any(entity and material_matches(entity, raw_label) for entity in query_entities):
        return True

    if node_type == "family" and any(term in node_label or node_label in term for term in family_match_terms):
        return True

    return len(node_label) > 1 and (node_label in query_lower or query_lower in node_label)


def _material_ancestors(graph: nx.DiGraph, node_id: str) -> list[str]:
    materials: list[str] = []
    seen: set[str] = set()
    frontier: list[tuple[str, int]] = [(node_id, 0)]

    while frontier:
        current, depth = frontier.pop(0)
        if depth >= 2:
            continue
        for predecessor, _, _ in graph.in_edges(current, data=True):
            if predecessor in seen:
                continue
            seen.add(predecessor)
            predecessor_type = _node_semantic_type(graph.nodes[predecessor])
            if predecessor_type == "material":
                materials.append(predecessor)
                continue
            frontier.append((predecessor, depth + 1))

    return materials


def _relation_priority(relation: str) -> int:
    priorities = {
        "belongs_to_family": 0,
        "has_property": 1,
        "has_evidence": 2,
        "reported_in": 3,
        "synthesized_by": 4,
        "characterized_by": 5,
        "doped_with": 6,
        "contains_element": 7,
    }
    return priorities.get(relation, 99)


def _evidence_display_label(node_id: str, fallback: str) -> str:
    if not node_id.startswith("evidence::"):
        return fallback

    parts = node_id.split("::")[1:]
    if parts[:1] == ["publication"] and len(parts) >= 2:
        parts = parts[2:]
    details: list[str] = []
    for part in parts:
        if part:
            details.append(part)

    if not details:
        return fallback
    return f"Evidence[{'; '.join(details)}]"


def _display_node_label(graph: nx.DiGraph, node_id: str) -> str:
    node = graph.nodes[node_id]
    label = str(node.get("label", node_id))
    if _node_semantic_type(node) == "evidence":
        return _evidence_display_label(node_id, label)
    return label


def _append_graph_relation(
    relation_lines: list[str],
    seen_relations: set[tuple[str, str, str]],
    graph: nx.DiGraph,
    source_id: str,
    target_id: str,
    relation: str,
) -> None:
    relation_key = (source_id, relation, target_id)
    if relation_key in seen_relations:
        return
    seen_relations.add(relation_key)
    relation_lines.append(
        f"  {_display_node_label(graph, source_id)} --[{relation}]--> {_display_node_label(graph, target_id)}"
    )


def _material_relation_lines(
    graph: nx.DiGraph,
    material_id: str,
    *,
    max_lines: int,
    relation_lines: list[str],
    seen_relations: set[tuple[str, str, str]],
) -> None:
    outgoing = list(graph.out_edges(material_id, data=True))
    outgoing.sort(key=lambda edge: (_relation_priority(str(edge[2].get("relation", ""))), _node_label_text(graph, edge[1])))

    family_edges: list[tuple[str, str, dict[str, object]]] = []
    property_edges: list[tuple[str, str, dict[str, object]]] = []
    source_edges: list[tuple[str, str, dict[str, object]]] = []
    other_edges: list[tuple[str, str, dict[str, object]]] = []

    for source, target, edge_data in outgoing:
        relation = str(edge_data.get("relation", "related_to"))
        target_type = _node_semantic_type(graph.nodes[target])
        if relation == "belongs_to_family" or target_type == "family":
            family_edges.append((source, target, edge_data))
        elif relation == "has_property" or target_type == "property":
            property_edges.append((source, target, edge_data))
        elif relation == "reported_in" or target_type == "source":
            source_edges.append((source, target, edge_data))
        else:
            other_edges.append((source, target, edge_data))

    for source, target, edge_data in family_edges + property_edges + source_edges + other_edges:
        relation = str(edge_data.get("relation", "related_to"))
        _append_graph_relation(relation_lines, seen_relations, graph, source, target, relation)
        if len(relation_lines) >= max_lines:
            return

        if relation == "has_property":
            for _, evidence_target, property_edge_data in graph.out_edges(target, data=True):
                if str(property_edge_data.get("relation", "")) != "has_evidence":
                    continue
                _append_graph_relation(
                    relation_lines,
                    seen_relations,
                    graph,
                    target,
                    evidence_target,
                    "has_evidence",
                )
                if len(relation_lines) >= max_lines:
                    return

        if relation == "reported_in":
            for _, evidence_target, publication_edge_data in graph.out_edges(target, data=True):
                if str(publication_edge_data.get("relation", "")) != "has_evidence":
                    continue
                _append_graph_relation(
                    relation_lines,
                    seen_relations,
                    graph,
                    target,
                    evidence_target,
                    "has_evidence",
                )
                if len(relation_lines) >= max_lines:
                    return


def _append_unique(values: list[str], seen: set[str], candidate: str) -> None:
    if candidate in seen:
        return
    seen.add(candidate)
    values.append(candidate)


def _graph_cache_mtime_ns(path: Path) -> int:
    return path.stat().st_mtime_ns if path.exists() else -1


def _matched_entity_labels(graph: nx.DiGraph, matched_nodes: list[str], *, top_k: int) -> list[str]:
    labels: list[str] = []
    seen: set[str] = set()
    for node_id in matched_nodes[:top_k]:
        label = str(graph.nodes[node_id].get("label", node_id)).strip()
        if not label or label in seen:
            continue
        seen.add(label)
        labels.append(label)
    return labels


def retrieve_from_graph(
    query: str,
    graph: nx.DiGraph,
    communities: dict[int, list[str]],
    community_summaries: dict[int, str],
    top_k: int = 5,
) -> tuple[list[Document], list[str], list[str]]:
    if nx is None or graph.number_of_nodes() == 0:
        return [], [], []

    query_entities = list(
        dict.fromkeys([*extract_query_entities(query), *link_query_entities(query)])
    )
    family_match_terms = _family_match_terms(query_entities)
    query_lower = query.lower()

    matched_nodes: list[str] = []
    seen_matched_nodes: set[str] = set()

    for node_id in graph.nodes():
        if _node_matches_query(
            graph,
            node_id,
            query_lower=query_lower,
            query_entities=query_entities,
            family_match_terms=family_match_terms,
        ):
            _append_unique(matched_nodes, seen_matched_nodes, node_id)

    anchor_materials: list[str] = []
    seen_anchor_materials: set[str] = set()
    for node_id in matched_nodes:
        node_type = _node_semantic_type(graph.nodes[node_id])
        if node_type == "material":
            _append_unique(anchor_materials, seen_anchor_materials, node_id)
            continue
        for material_id in _material_ancestors(graph, node_id):
            _append_unique(anchor_materials, seen_anchor_materials, material_id)

    graph_documents: list[Document] = []
    matched_entities = _matched_entity_labels(graph, matched_nodes, top_k=top_k)

    relation_lines: list[str] = []
    seen_relations: set[tuple[str, str, str]] = set()
    for material_id in anchor_materials[:top_k]:
        _material_relation_lines(
            graph,
            material_id,
            max_lines=30,
            relation_lines=relation_lines,
            seen_relations=seen_relations,
        )

    if relation_lines:
        graph_documents.append(
            Document(
                page_content="知识图谱检索结果：\n" + "\n".join(relation_lines[:30]),
                metadata={
                    "source": "knowledge_graph",
                    "source_name": "GraphRAG",
                    "modality": "graph_context",
                    "matched_entities": matched_entities,
                },
            )
        )

    matched_summary_ids: list[int] = []
    seen_summary_ids: set[int] = set()
    for community_id, members in communities.items():
        if any(entity_node in members for entity_node in matched_nodes) and community_id not in seen_summary_ids:
            seen_summary_ids.add(community_id)
            matched_summary_ids.append(community_id)

    for community_id, summary in community_summaries.items():
        summary_lower = summary.lower()
        if any(entity.lower() in summary_lower for entity in query_entities) and community_id not in seen_summary_ids:
            seen_summary_ids.add(community_id)
            matched_summary_ids.append(community_id)

    matched_summaries = [community_summaries[community_id] for community_id in matched_summary_ids if community_id in community_summaries]

    if matched_summaries:
        graph_documents.append(
            Document(
                page_content="相关材料社区概览：\n" + "\n".join(f"  - {summary}" for summary in matched_summaries[:5]),
                metadata={
                    "source": "knowledge_graph",
                    "source_name": "GraphRAG-Community",
                    "modality": "graph_community",
                },
            )
        )

    return graph_documents, matched_entities, matched_summaries


@lru_cache(maxsize=1)
def _load_graph_and_communities(
    jsonl_path: str,
    mtime_ns: int,
    algorithm: str,
) -> tuple[Any, dict[int, list[str]], dict[int, str]]:
    del mtime_ns
    graph = build_graph(load_records(Path(jsonl_path)))
    if graph.number_of_nodes() == 0:
        return graph, {}, {}

    communities = detect_communities(graph, algorithm=algorithm)
    summaries = generate_community_summaries(graph, communities)

    logger.info(
        "GraphRAG loaded graph with %d nodes, %d edges, %d communities",
        graph.number_of_nodes(),
        graph.number_of_edges(),
        len(communities),
    )
    return graph, communities, summaries


def graph_rag_retrieve(
    query: str,
    *,
    extraction_path: Path,
    community_algorithm: str,
    top_k: int,
) -> tuple[list[Document], list[str], list[str]]:
    if not extraction_path.exists():
        return [], [], []

    graph, communities, summaries = _load_graph_and_communities(
        str(extraction_path),
        _graph_cache_mtime_ns(extraction_path),
        community_algorithm,
    )
    return retrieve_from_graph(query, graph, communities, summaries, top_k=top_k)
