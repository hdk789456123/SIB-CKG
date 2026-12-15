from __future__ import annotations

import pytest

from backend.config.containers import Container
from backend.config.settings import AppSettings
from backend.config.v2_features import V2FeatureSettings
from backend.infrastructure.tools.factory import build_graph_query_tool, build_query_rewriter


class _Registry:
    def __init__(self, configured: bool) -> None:
        self.configured = configured

    def is_configured(self, role) -> bool:  # type: ignore[no-untyped-def]
        return self.configured

    def get(self, role):  # type: ignore[no-untyped-def]
        return object()


def _features(**kw: object) -> V2FeatureSettings:
    return V2FeatureSettings(_env_file=None, **kw)  # type: ignore[call-arg]


def test_everything_is_off_by_default() -> None:
    features = _features()
    assert build_query_rewriter(features, _Registry(True)) is None  # type: ignore[arg-type]
    assert build_graph_query_tool(features, AppSettings(_env_file=None)) is None  # type: ignore[call-arg]


def test_rewriter_needs_flag_budget_and_a_fast_model() -> None:
    on = _features(CORRECTIVE_RETRIEVAL_ENABLED=True)
    assert build_query_rewriter(on, _Registry(True)) is not None  # type: ignore[arg-type]
    assert build_query_rewriter(on, _Registry(False)) is None  # type: ignore[arg-type]
    assert build_query_rewriter(_features(CORRECTIVE_RETRIEVAL_ENABLED=True, MAX_QUERY_REWRITES=0), _Registry(True)) is None  # type: ignore[arg-type]


def test_graph_tool_degrades_instead_of_raising() -> None:
    settings = AppSettings(_env_file=None)  # type: ignore[call-arg]
    assert build_graph_query_tool(_features(GRAPH_QUERY_ENABLED=True), settings) is None  # no password
    unreachable = _features(GRAPH_QUERY_ENABLED=True, NEO4J_PASSWORD="x", NEO4J_URI="bolt://127.0.0.1:1")
    assert build_graph_query_tool(unreachable, settings) is None  # database down -> no startup failure

    class Reader:
        def read(self, *a, **k):  # type: ignore[no-untyped-def]
            return []

    tool = build_graph_query_tool(_features(GRAPH_QUERY_ENABLED=True, GRAPH_QUERY_TEXT2CYPHER=False), settings, reader=Reader())
    assert tool is not None and tool._text2cypher is None


@pytest.mark.parametrize("enabled", [False, True])
def test_container_workflow_nodes_follow_flags(monkeypatch: pytest.MonkeyPatch, enabled: bool) -> None:
    monkeypatch.setenv("CORRECTIVE_RETRIEVAL_ENABLED", str(enabled).lower())
    monkeypatch.setenv("CHAT_PRIMARY_PROVIDER", "openai")
    monkeypatch.setenv("CHAT_PRIMARY_MODEL", "m")
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    container = Container(settings=AppSettings(_env_file=None, memory_enabled=False))  # type: ignore[call-arg]
    nodes = set(container.research_workflow._graph.get_graph().nodes)
    assert ("rewrite_query" in nodes) is enabled
    assert "graph_query" not in nodes
