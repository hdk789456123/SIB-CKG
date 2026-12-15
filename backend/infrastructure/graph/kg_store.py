"""Graph backends for the v2 knowledge graph (plan v2, R3): networkx (offline / CI) and
Neo4j (production). The Neo4j driver is imported lazily so the rest of the system and
the test-suite run without it.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import networkx as nx

from backend.infrastructure.graph.kg_builder import GraphData
from backend.infrastructure.graph.ontology import CONSTRAINTS, NODE_LABELS

# ── networkx ──────────────────────────────────────────────────────────────────

# XML 1.0 Char production. Keep tabs/newlines/CR and all legal supplementary-plane
# characters; MinerU sometimes leaves NUL/form-feed/C0 controls in otherwise valid text.
_XML_ILLEGAL = re.compile("[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]")


def to_networkx(graph: GraphData) -> nx.MultiDiGraph:
    result = nx.MultiDiGraph()
    for key, props in graph.nodes.items():
        result.add_node(key, **props)
    for (source, relation, target), props in graph.edges.items():
        result.add_edge(source, target, key=relation, relation=relation, **props)
    return result


def _xml_safe_container(value: Any) -> Any:
    if isinstance(value, str):
        return _XML_ILLEGAL.sub("\uFFFD", value)
    if isinstance(value, dict):
        return {_xml_safe_container(key): _xml_safe_container(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_xml_safe_container(item) for item in value]
    return value


def _graphml_safe(value: Any) -> Any:
    """Sanitize only the GraphML presentation copy; JSONL retains the raw evidence."""
    if value is None:
        return ""
    if isinstance(value, (list, dict, tuple)):
        return json.dumps(_xml_safe_container(value), ensure_ascii=False)
    return _xml_safe_container(value)


def write_graph_files(graph: GraphData, out_dir: Path) -> dict[str, Path]:
    """GraphML (for Gephi / Cytoscape) + JSONL node and edge dumps (for any tool)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    nodes_path, edges_path, graphml_path = out_dir / "nodes.jsonl", out_dir / "edges.jsonl", out_dir / "graph.graphml"
    with nodes_path.open("w", encoding="utf-8") as handle:
        for key, props in graph.nodes.items():
            handle.write(json.dumps({"id": key, **props}, ensure_ascii=False) + "\n")
    with edges_path.open("w", encoding="utf-8") as handle:
        for (source, relation, target), props in graph.edges.items():
            handle.write(json.dumps({"source": source, "relation": relation, "target": target, **props}, ensure_ascii=False) + "\n")
    safe = nx.MultiDiGraph()
    for key, props in graph.nodes.items():
        safe.add_node(key, **{name: _graphml_safe(value) for name, value in props.items()})
    for (source, relation, target), props in graph.edges.items():
        safe.add_edge(source, target, key=relation, relation=relation, **{n: _graphml_safe(v) for n, v in props.items()})
    nx.write_graphml(safe, graphml_path)
    return {"nodes": nodes_path, "edges": edges_path, "graphml": graphml_path}


def graph_statistics(graph: GraphData) -> dict[str, Any]:
    degree: Counter[str] = Counter()
    for source, _, target in graph.edges:
        degree[source] += 1
        degree[target] += 1
    undirected = nx.Graph()
    undirected.add_nodes_from(graph.nodes)
    undirected.add_edges_from((source, target) for source, _, target in graph.edges)
    components = list(nx.connected_components(undirected)) if graph.nodes else []
    measurements = [node for node in graph.nodes.values() if node["_label"] == "Measurement"]
    by_property = Counter(node.get("property") for node in measurements)
    with_conditions = sum(
        1
        for node in measurements
        if any(node.get(name) is not None for name in ("current_density_mA_g", "c_rate", "cycle_number", "voltage_high_V"))
    )
    return {
        "nodes": len(graph.nodes),
        "edges": len(graph.edges),
        "nodes_by_label": graph.count_by_label(),
        "edges_by_relation": graph.count_by_relation(),
        "mean_degree": round(sum(degree.values()) / max(len(graph.nodes), 1), 3),
        "connected_components": len(components),
        "largest_component_share": round(max((len(c) for c in components), default=0) / max(len(graph.nodes), 1), 4),
        "measurements_by_property": dict(sorted(by_property.items())),
        "measurements_with_conditions": with_conditions,
        "measurements_with_conditions_share": round(with_conditions / max(len(measurements), 1), 4),
    }


# ── Neo4j ─────────────────────────────────────────────────────────────────────


def _batched(items: list[dict[str, Any]], size: int) -> Iterator[list[dict[str, Any]]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _neo4j_value(value: Any) -> Any:
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return value


class Neo4jGraphStore:
    """Idempotent bulk loader (``UNWIND`` + ``MERGE``) and read-only query access."""

    def __init__(
        self,
        uri: str = "",
        user: str = "",
        password: str = "",
        *,
        database: str | None = None,
        driver: Any = None,
    ) -> None:
        if driver is None:
            from neo4j import GraphDatabase  # lazy: optional dependency

            driver = GraphDatabase.driver(uri, auth=(user, password))
        self._driver = driver
        self._database = database

    def close(self) -> None:
        self._driver.close()

    def ensure_constraints(self) -> None:
        with self._driver.session(database=self._database) as session:
            for statement in CONSTRAINTS:
                session.run(statement)

    def load(self, graph: GraphData, *, batch_size: int = 1000) -> dict[str, int]:
        self.ensure_constraints()
        nodes_by_label: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for props in graph.nodes.values():
            label, key = props["_label"], props["_key"]
            clean = {name: _neo4j_value(value) for name, value in props.items() if not name.startswith("_") and value is not None}
            clean[NODE_LABELS[label]] = key
            nodes_by_label[label].append(clean)
        edges_by_type: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
        for (source, relation, target), props in graph.edges.items():
            source_node, target_node = graph.nodes[source], graph.nodes[target]
            edges_by_type[(source_node["_label"], relation, target_node["_label"])].append(
                {"s": source_node["_key"], "t": target_node["_key"], "props": {k: _neo4j_value(v) for k, v in props.items() if v is not None}}
            )
        counts = {"nodes": 0, "edges": 0}
        with self._driver.session(database=self._database) as session:
            for label, rows in nodes_by_label.items():
                key = NODE_LABELS[label]
                for batch in _batched(rows, batch_size):
                    session.run(f"UNWIND $rows AS row MERGE (n:{label} {{{key}: row.{key}}}) SET n += row", rows=batch)
                    counts["nodes"] += len(batch)
            for (source_label, relation, target_label), rows in edges_by_type.items():
                source_key, target_key = NODE_LABELS[source_label], NODE_LABELS[target_label]
                for batch in _batched(rows, batch_size):
                    session.run(
                        f"UNWIND $rows AS row MATCH (a:{source_label} {{{source_key}: row.s}}) "
                        f"MATCH (b:{target_label} {{{target_key}: row.t}}) "
                        f"MERGE (a)-[r:{relation}]->(b) SET r += row.props",
                        rows=batch,
                    )
                    counts["edges"] += len(batch)
        return counts

    def read(self, cypher: str, parameters: dict[str, Any] | None = None, *, timeout_s: float = 10.0) -> list[dict[str, Any]]:
        from neo4j import Query

        with self._driver.session(database=self._database, default_access_mode="READ") as session:
            result = session.run(Query(cypher, timeout=timeout_s), parameters or {})
            return [record.data() for record in result]
