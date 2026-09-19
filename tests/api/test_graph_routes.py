from __future__ import annotations

import networkx as nx
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.deps import get_graph_service
from backend.infrastructure.graph.serializer import export_d3


class DummyGraphService:
    def __init__(self) -> None:
        self.data_calls: list[bool] = []
        self.export_calls = 0

    def get_graph_data(self, *, refresh: bool = False):
        self.data_calls.append(refresh)
        return {
            "nodes": [
                {
                    "id": "NaFePO4",
                    "label": "NaFePO4",
                    "type": "material",
                    "color": "#4f9cf9",
                    "degree": 2,
                }
            ],
            "links": [
                {
                    "source": "NaFePO4",
                    "target": "paper-a",
                    "relation": "cited_in",
                }
            ],
        }

    def export_graphml(self) -> str:
        self.export_calls += 1
        return "<graphml><graph edgedefault=\"directed\" /></graphml>"


def test_graph_routes_match_frontend_contract() -> None:
    app = create_app()
    service = DummyGraphService()
    app.dependency_overrides[get_graph_service] = lambda: service
    client = TestClient(app)

    data_resp = client.get("/graph/data")
    refresh_resp = client.get("/graph/data", params={"refresh": True})
    export_resp = client.get("/graph/export")

    assert data_resp.status_code == 200
    assert data_resp.json() == {
        "nodes": [
            {
                "id": "NaFePO4",
                "label": "NaFePO4",
                "type": "material",
                "color": "#4f9cf9",
                "degree": 2,
            }
        ],
        "links": [
            {
                "source": "NaFePO4",
                "target": "paper-a",
                "relation": "cited_in",
            }
        ],
    }
    assert refresh_resp.status_code == 200
    assert export_resp.status_code == 200
    assert export_resp.text == "<graphml><graph edgedefault=\"directed\" /></graphml>"
    assert export_resp.headers["content-type"].startswith("application/xml")
    assert (
        export_resp.headers["content-disposition"]
        == "attachment; filename=knowledge_graph.graphml"
    )
    assert service.data_calls == [False, True]
    assert service.export_calls == 1


def test_graph_serializer_orders_nodes_and_links_deterministically() -> None:
    graph = nx.DiGraph()
    graph.add_node("b", label="B", type="material", color="#111")
    graph.add_node("a", label="A", type="material", color="#222")
    graph.add_edge("b", "a", relation="linked")
    graph.add_edge("a", "b", relation="reverse")

    payload = export_d3(graph)

    assert payload == {
        "nodes": [
            {"id": "a", "label": "A", "type": "material", "color": "#222", "degree": 2},
            {"id": "b", "label": "B", "type": "material", "color": "#111", "degree": 2},
        ],
        "links": [
            {"source": "a", "target": "b", "relation": "reverse"},
            {"source": "b", "target": "a", "relation": "linked"},
        ],
    }
