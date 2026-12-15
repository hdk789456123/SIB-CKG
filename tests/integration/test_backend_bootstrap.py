from __future__ import annotations

import re
import sys
from collections import defaultdict
from importlib import import_module
from pathlib import Path

import pytest
from fastapi.routing import APIRoute

_FORBIDDEN_LEGACY_BACKEND_MODULE_PREFIXES = (
    "backend.infrastructure.legacy",
    "backend.infrastructure.legacy.research_bridge",
    "backend.infrastructure.legacy.runtime_settings",
)


def _current_symbol(module_name: str, symbol_name: str):
    return getattr(import_module(module_name), symbol_name)


def _container_class():
    return _current_symbol("backend.config.containers", "Container")


def _app_settings_class():
    return _current_symbol("backend.config.settings", "AppSettings")


def _matches_forbidden_legacy_backend_prefix(module_name: str) -> bool:
    return any(
        module_name == prefix or module_name.startswith(f"{prefix}.")
        for prefix in _FORBIDDEN_LEGACY_BACKEND_MODULE_PREFIXES
    )


def _assert_legacy_backend_modules_absent() -> None:
    assert not any(
        _matches_forbidden_legacy_backend_prefix(name) for name in sys.modules
    )


@pytest.mark.parametrize(
    ("module_name", "expected"),
    [
        ("backend.infrastructure.legacy", True),
        ("backend.infrastructure.legacy.research_bridge", True),
        ("backend.infrastructure.legacy.runtime_settings", True),
        ("backend.infrastructure.retrieval.search", False),
    ],
)
def test_forbidden_legacy_backend_prefixes_cover_deleted_bridge_package(
    module_name: str,
    expected: bool,
) -> None:
    assert _matches_forbidden_legacy_backend_prefix(module_name) is expected


def test_new_backend_package_imports() -> None:
    import backend  # noqa: F401
    import backend.api  # noqa: F401
    import backend.api.app as backend_api_app
    import backend.application  # noqa: F401
    import backend.config  # noqa: F401
    import backend.domain  # noqa: F401
    import backend.infrastructure  # noqa: F401
    import backend.workflows  # noqa: F401

    assert backend_api_app.create_app.__module__ == "backend.api.app"


def test_container_constructs_research_workflow() -> None:
    container = _container_class()()

    workflow = container.research_workflow

    assert isinstance(
        workflow, _current_symbol("backend.workflows.research.graph", "ResearchWorkflow")
    )


def test_container_wires_phase2_services_without_legacy_bridge() -> None:
    container = _container_class()()
    workflow = container.research_workflow

    assert workflow._planner is container.planner_service
    assert workflow._retriever is container.retrieval_service
    assert workflow._answerer is container.answer_service
    assert workflow._verifier is container.verification_service
    assert not hasattr(_container_class(), "legacy_research_bridge")
    assert not hasattr(_container_class(), "legacy_runtime_settings_loader")
    assert not hasattr(_container_class(), "research_chat_service")
    _assert_legacy_backend_modules_absent()


def test_container_uses_shared_research_chat_service_assembly_entrypoint() -> None:
    container = _container_class()()

    chat_service = container.build_research_chat_service()

    assert container.tasks_service.chat_service is chat_service
    _assert_legacy_backend_modules_absent()


def test_create_app_bootstraps_container_for_phase2_chat_path() -> None:
    from backend.api.app import create_app

    app = create_app()

    container = app.state.container
    assert container.__class__.__module__ == "backend.config.containers"
    assert container.__class__.__name__ == "Container"
    assert isinstance(
        container.research_workflow,
        _current_symbol("backend.workflows.research.graph", "ResearchWorkflow"),
    )
    _assert_legacy_backend_modules_absent()


def test_rebuilt_app_includes_memory_routes() -> None:
    from backend.api.app import create_app

    app = create_app()
    route_methods: dict[str, set[str]] = defaultdict(set)
    for route in app.routes:
        if isinstance(route, APIRoute):
            route_methods[route.path].update(route.methods or set())

    assert "/memory" in route_methods
    assert {"GET", "POST", "DELETE"}.issubset(route_methods["/memory"])
    assert "/memory/session/status" in route_methods
    assert "GET" in route_methods["/memory/session/status"]




def test_rebuilt_app_includes_image_search_route() -> None:
    from backend.api.app import create_app

    app = create_app()
    route_methods: dict[str, set[str]] = defaultdict(set)
    for route in app.routes:
        if isinstance(route, APIRoute):
            route_methods[route.path].update(route.methods or set())

    assert "/image/search" in route_methods
    assert "POST" in route_methods["/image/search"]

def test_rebuilt_app_includes_eval_routes() -> None:
    from backend.api.app import create_app

    app = create_app()
    route_methods: dict[str, set[str]] = defaultdict(set)
    for route in app.routes:
        if isinstance(route, APIRoute):
            route_methods[route.path].update(route.methods or set())

    assert "/eval/ragas" in route_methods
    assert "POST" in route_methods["/eval/ragas"]
    assert "/eval/ragas/status" in route_methods
    assert "GET" in route_methods["/eval/ragas/status"]
    assert "/eval/ragas/report" in route_methods
    assert "GET" in route_methods["/eval/ragas/report"]


def test_rebuilt_app_includes_graph_routes() -> None:
    from backend.api.app import create_app

    app = create_app()
    route_methods: dict[str, set[str]] = defaultdict(set)
    for route in app.routes:
        if isinstance(route, APIRoute):
            route_methods[route.path].update(route.methods or set())

    assert "/graph/data" in route_methods
    assert "GET" in route_methods["/graph/data"]
    assert "/graph/export" in route_methods
    assert "GET" in route_methods["/graph/export"]


def test_rebuilt_app_includes_export_routes() -> None:
    from backend.api.app import create_app

    app = create_app()
    route_methods: dict[str, set[str]] = defaultdict(set)
    for route in app.routes:
        if isinstance(route, APIRoute):
            route_methods[route.path].update(route.methods or set())

    assert "/export/csv" in route_methods
    assert "GET" in route_methods["/export/csv"]
    assert "/export/jsonl" in route_methods
    assert "GET" in route_methods["/export/jsonl"]


def test_rebuilt_app_includes_tasks_route() -> None:
    from backend.api.app import create_app

    app = create_app()
    route_methods: dict[str, set[str]] = defaultdict(set)
    for route in app.routes:
        if isinstance(route, APIRoute):
            route_methods[route.path].update(route.methods or set())

    assert "/tasks/run" in route_methods
    assert "POST" in route_methods["/tasks/run"]


def test_container_wires_eval_service_from_runtime_and_gateway() -> None:
    container = _container_class()()

    service = container.eval_service

    assert isinstance(service, _current_symbol("backend.application.eval.service", "EvalService"))
    assert service.runtime is container.eval_runtime
    assert isinstance(
        service.runtime, _current_symbol("backend.infrastructure.eval", "EvalRuntimeState")
    )
    assert service.gateway is container.eval_gateway
    assert isinstance(
        service.gateway,
        _current_symbol("backend.infrastructure.eval", "RagasEvalGateway"),
    )


def test_container_wires_graph_service_with_explicit_infrastructure_gateway_boundary() -> None:
    container = _container_class()()

    service = container.graph_service

    assert isinstance(service, _current_symbol("backend.application.graph.service", "GraphService"))
    assert service.gateway is container.graph_gateway
    assert container.graph_gateway.__class__.__module__ == "backend.infrastructure.graph.legacy_gateway"
    _assert_legacy_backend_modules_absent()


def test_container_wires_image_search_service_with_explicit_infrastructure_gateway_boundary() -> None:
    container = _container_class()()

    service = container.image_search_service

    assert isinstance(
        service, _current_symbol("backend.application.image_search.service", "ImageSearchService")
    )
    assert service.runtime is container.retrieval_runtime
    assert service.gateway is container.image_search_gateway
    assert (
        container.image_search_gateway.__class__.__module__
        == "backend.infrastructure.image_search.gateway"
    )
    assert container.image_search_gateway.__class__.__name__ == "NativeImageSearchGateway"
    _assert_legacy_backend_modules_absent()


def test_container_exposes_phase3_checkpointer_factory() -> None:
    container = _container_class()(_app_settings_class()(memory_enabled=False))

    assert container.checkpointer_factory is not None
    assert container.checkpointer_factory.build() is None


def test_container_wires_retrieval_service_from_runtime_settings() -> None:
    settings = _app_settings_class()(project_root=Path("/tmp/sib"))
    container = _container_class()(settings)

    service = container.retrieval_service

    assert service._runtime_settings is container.retrieval_runtime
    assert service._runtime_settings.project_root == Path("/tmp/sib")


def test_container_exposes_phase4a_retrieval_runtime() -> None:
    settings = _app_settings_class()(
        project_root=Path("/tmp/sib"),
        data_dir=Path("data/raw"),
        processed_dir=Path("data/processed"),
        chroma_dir=Path("vector_store/chroma"),
    )
    container = _container_class()(settings)

    runtime = container.retrieval_runtime

    assert isinstance(
        runtime,
        _current_symbol("backend.infrastructure.retrieval", "RetrievalRuntimeSettings"),
    )
    assert runtime.project_root == Path("/tmp/sib")
    assert runtime.data_dir == Path("/tmp/sib/data/raw")


def test_container_wires_verification_service_without_legacy_loader_dependency() -> None:
    container = _container_class()()

    verifier = container.verification_service

    assert isinstance(
        verifier,
        _current_symbol("backend.infrastructure.research.verification", "VerificationService"),
    )


def test_container_exposes_mcp_runtime_and_wires_it_into_workflow() -> None:
    settings = _app_settings_class()(_env_file=None, mcp_enabled=False)
    container = _container_class()(settings)

    assert container.mcp_runtime is not None
    assert container.research_workflow._mcp_runtime is container.mcp_runtime


def test_create_app_invokes_langsmith_enable(monkeypatch) -> None:
    from backend.api.app import create_app

    observed: dict[str, object] = {}

    def fake_enable(settings):
        observed["settings"] = settings
        return False

    monkeypatch.setattr("backend.api.app.enable_langsmith_tracing", fake_enable)
    settings = _app_settings_class()(_env_file=None)

    app = create_app(settings)

    assert observed["settings"] is settings
    assert app.state.container.settings is settings


def test_container_uses_backend_native_gateway_names() -> None:
    container = _container_class()()

    assert container.graph_gateway.__class__.__name__ == "GraphGateway"
    assert container.eval_gateway.__class__.__name__ == "RagasEvalGateway"
    assert container.image_search_gateway.__class__.__name__ == "NativeImageSearchGateway"


@pytest.mark.skipif(
    not Path("docs/superpowers/2026-04-24-backend-rebuild-design-gap-crosswalk.md").exists(),
    reason="historical rebuild crosswalk was removed from the repository",
)
def test_design_gap_crosswalk_exists() -> None:
    path = Path("docs/superpowers/2026-04-24-backend-rebuild-design-gap-crosswalk.md")
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    assert "2026-04-21 Backend Rebuild Design Crosswalk" in text
    assert "capability-based registries: complete" in text
    assert "backend-native integrations: complete" in text
    assert "backend-native ingestion/indexing: complete" in text
    assert "live runtime no longer depends on src/: complete" in text


def test_runtime_docs_match_backend_native_cutover_state() -> None:
    readme = Path("README.md").read_text(encoding="utf-8")
    architecture = Path("ARCHITECTURE.md").read_text(encoding="utf-8")

    assert "# SIB-CKG" in readme
    assert "> **技术基线**：Backend v0.5.0 · Frontend v0.5.0" in readme
    assert "> **当前运行时**：后端入口 `backend.api.app:app`" in readme
    assert "GraphRAG" in readme and "RAGAS 评测" in readme and "MCP" in readme
    assert "API → Application → Workflow → Domain ← Infrastructure" in architecture
    assert "backend/config/containers.py" in architecture
    assert "backend/workflows/research/graph.py" in architecture
    assert "Container` 是唯一显式装配中心" in architecture


@pytest.mark.skipif(
    not Path("docs/superpowers/2026-04-24-backend-native-closeout.md").exists(),
    reason="historical closeout report was removed from the repository",
)
def test_closeout_doc_matches_verified_acceptance_summary() -> None:
    closeout = Path(
        "docs/superpowers/2026-04-24-backend-native-closeout.md"
    ).read_text(encoding="utf-8")

    assert "2026-04-21 backend rebuild 设计目标已完成并收口。" in closeout
    assert "live runtime 已完全收口到 `backend/`。" in closeout
    assert "旧 `src/` runtime 与 `legacy_compat.py` compatibility boundary 已移除。" in closeout
    assert re.search(r"结果：`\d+ passed(?: in [\d.]+s)?`", closeout)
    assert "结果：`Success: no issues found in 9 source files`" in closeout
    assert "结果：`Test Files 11 passed`, `Tests 48 passed`" in closeout
    assert "LangSmith tracing 的 `403 Forbidden` 告警已不再复现" in closeout
    assert "LangSmith 环境缓存污染，现已修复" in closeout
