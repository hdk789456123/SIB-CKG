from backend.domain.graph import GraphData, GraphLink, GraphNode


def test_graph_domain_payload_round_trip() -> None:
    payload = GraphData(
        nodes=[GraphNode(id="na", label="Na", type="element", color="#fff", degree=1)],
        links=[GraphLink(source="na", target="o", relation="bonds")],
    )

    assert payload.nodes[0].label == "Na"
    assert payload.links[0].relation == "bonds"
