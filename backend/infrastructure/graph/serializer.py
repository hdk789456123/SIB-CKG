from __future__ import annotations

import io
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import networkx as nx


def export_d3(graph: nx.DiGraph) -> dict[str, Any]:
    nodes = [
        {
            "id": str(node_id),
            "label": attrs.get("label", str(node_id)),
            "type": attrs.get("type", "unknown"),
            "color": attrs.get("color", "#888"),
            "degree": graph.degree(node_id),
        }
        for node_id, attrs in sorted(graph.nodes(data=True), key=lambda item: str(item[0]))
    ]

    links = [
        {
            "source": str(src),
            "target": str(tgt),
            "relation": attrs.get("relation", ""),
        }
        for src, tgt, attrs in sorted(
            graph.edges(data=True),
            key=lambda item: (str(item[0]), str(item[1]), str(item[2].get("relation", ""))),
        )
    ]
    return {"nodes": nodes, "links": links}


def export_graphml(graph: nx.DiGraph) -> str:
    import networkx as nx

    buffer = io.BytesIO()
    nx.write_graphml(graph, buffer)
    return buffer.getvalue().decode("utf-8")
