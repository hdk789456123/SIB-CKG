from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.infrastructure.graph.loader import load_records


def build_graph(records):
    from backend.infrastructure.graph.builder import build_graph as native_build_graph

    return native_build_graph(records)


def export_d3(graph):
    from backend.infrastructure.graph.serializer import export_d3 as native_export_d3

    return native_export_d3(graph)


def export_graphml(graph):
    from backend.infrastructure.graph.serializer import export_graphml as native_export_graphml

    return native_export_graphml(graph)


class GraphGateway:
    def __init__(self, project_root: Path) -> None:
        self._project_root = project_root
        self._cached_jsonl_path_str: str | None = None
        self._cached_graph_data: dict[str, Any] | None = None

    def _build_native_graph(self, *, jsonl_path: Path):
        records = load_records(jsonl_path)
        return build_graph(records)

    def get_graph_data(self, *, jsonl_path: Path, refresh: bool) -> dict[str, Any]:
        jsonl_path_str = str(jsonl_path)
        if refresh:
            self._cached_jsonl_path_str = None
            self._cached_graph_data = None

        if self._cached_jsonl_path_str == jsonl_path_str and self._cached_graph_data is not None:
            return self._cached_graph_data

        graph = self._build_native_graph(jsonl_path=Path(jsonl_path_str))
        self._cached_graph_data = export_d3(graph)
        self._cached_jsonl_path_str = jsonl_path_str
        return self._cached_graph_data

    def export_graphml(self, *, jsonl_path: Path) -> str:
        graph = self._build_native_graph(jsonl_path=Path(jsonl_path))
        return export_graphml(graph)
