from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.application.graph.service import EXTRACTION_PREVIEW_JSONL, GraphService
from backend.domain.graph import GraphData


class FakeGraphGateway:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Path, bool | None]] = []

    def get_graph_data(self, *, jsonl_path: Path, refresh: bool) -> dict[str, Any]:
        self.calls.append(("data", jsonl_path, refresh))
        return {
            "nodes": [
                {
                    "id": "n1",
                    "label": "NaFePO4",
                    "type": "material",
                    "color": "#4f9cf9",
                    "degree": 1,
                }
            ],
            "links": [],
        }

    def export_graphml(self, *, jsonl_path: Path) -> str:
        self.calls.append(("export", jsonl_path, None))
        return "<graphml />"


def test_graph_service_reads_extraction_preview_jsonl_for_data(tmp_path: Path) -> None:
    gateway = FakeGraphGateway()
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()
    service = GraphService(processed_dir=processed_dir, gateway=gateway)

    payload = service.get_graph_data(refresh=False)

    assert isinstance(payload, GraphData)
    assert payload.nodes[0].id == "n1"
    assert gateway.calls == [("data", processed_dir / EXTRACTION_PREVIEW_JSONL, False)]


def test_graph_service_passes_refresh_flag_through_to_gateway(tmp_path: Path) -> None:
    gateway = FakeGraphGateway()
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()
    service = GraphService(processed_dir=processed_dir, gateway=gateway)

    service.get_graph_data(refresh=True)

    assert gateway.calls == [("data", processed_dir / EXTRACTION_PREVIEW_JSONL, True)]


def test_graph_service_exports_graphml_from_same_jsonl_source(tmp_path: Path) -> None:
    gateway = FakeGraphGateway()
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()
    service = GraphService(processed_dir=processed_dir, gateway=gateway)

    xml = service.export_graphml()

    assert xml == "<graphml />"
    assert gateway.calls == [("export", processed_dir / EXTRACTION_PREVIEW_JSONL, None)]
