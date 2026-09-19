from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from backend.domain.graph import GraphData

EXTRACTION_PREVIEW_JSONL = "extraction_preview.jsonl"


class GraphGateway(Protocol):
    def get_graph_data(self, *, jsonl_path: Path, refresh: bool) -> dict[str, Any]: ...

    def export_graphml(self, *, jsonl_path: Path) -> str: ...


@dataclass(slots=True)
class GraphService:
    processed_dir: Path
    gateway: GraphGateway

    def _jsonl_path(self) -> Path:
        return self.processed_dir / EXTRACTION_PREVIEW_JSONL

    def get_graph_data(self, *, refresh: bool = False) -> GraphData:
        payload = self.gateway.get_graph_data(
            jsonl_path=self._jsonl_path(),
            refresh=refresh,
        )
        return GraphData.model_validate(payload)

    def export_graphml(self) -> str:
        return self.gateway.export_graphml(jsonl_path=self._jsonl_path())
