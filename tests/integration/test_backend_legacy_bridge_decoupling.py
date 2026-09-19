from __future__ import annotations

import builtins
import importlib
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_FORBIDDEN_IMPORT_PREFIXES = (
    "backend.infrastructure.legacy.research_bridge",
    "backend.infrastructure.legacy.runtime_settings",
)
_LEGACY_BRIDGE_PATHS = (
    Path("backend/infrastructure/legacy/__init__.py"),
    Path("backend/infrastructure/legacy/research_bridge.py"),
    Path("backend/infrastructure/legacy/runtime_settings.py"),
)
_REBUILT_BACKEND_MODULE_PREFIXES = (
    "backend.config.containers",
    "backend.config.settings",
    "backend.api.app",
    "backend.api.deps",
    "backend.api.routes",
    "backend.api.routes.chat",
    "backend.api.routes.tasks",
    "backend.api.schemas.chat",
    "backend.application.research_chat",
    "backend.application.tasks",
    "backend.domain.chat",
    "backend.workflows.research",
)


def _matches_forbidden_prefix(module_name: str) -> bool:
    return any(
        module_name == prefix or module_name.startswith(f"{prefix}.")
        for prefix in _FORBIDDEN_IMPORT_PREFIXES
    )


def _assert_not_legacy_module(module_name: str) -> None:
    if _matches_forbidden_prefix(module_name):
        raise AssertionError(f"legacy backend module import blocked: {module_name}")


def _block_legacy_imports(monkeypatch: pytest.MonkeyPatch) -> None:
    for module_name in list(sys.modules):
        if _matches_forbidden_prefix(module_name):
            sys.modules.pop(module_name, None)

    original_import_module = importlib.import_module
    original_dunder_import = builtins.__import__

    def guarded_import_module(name: str, package: str | None = None):
        _assert_not_legacy_module(name)
        return original_import_module(name, package)

    def guarded_dunder_import(name, globals=None, locals=None, fromlist=(), level=0):
        if isinstance(name, str) and level == 0:
            _assert_not_legacy_module(name)
            if isinstance(fromlist, (tuple, list)):
                for imported_name in fromlist:
                    if isinstance(imported_name, str):
                        _assert_not_legacy_module(f"{name}.{imported_name}")
        return original_dunder_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(importlib, "import_module", guarded_import_module)
    monkeypatch.setattr(builtins, "__import__", guarded_dunder_import)


def _clear_rebuilt_backend_modules() -> None:
    for module_name in list(sys.modules):
        if any(
            module_name == prefix or module_name.startswith(f"{prefix}.")
            for prefix in _REBUILT_BACKEND_MODULE_PREFIXES
        ):
            sys.modules.pop(module_name, None)


def _assert_legacy_modules_absent() -> None:
    assert not any(_matches_forbidden_prefix(name) for name in sys.modules)


def test_backend_legacy_bridge_package_files_are_deleted() -> None:
    repo_root = Path(__file__).resolve().parents[2]

    for relative_path in _LEGACY_BRIDGE_PATHS:
        assert not (repo_root / relative_path).exists()


def test_backend_legacy_package_root_is_not_importable() -> None:
    sys.modules.pop("backend.infrastructure.legacy", None)

    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("backend.infrastructure.legacy")


@pytest.mark.parametrize(
    ("module_name", "expected"),
    [
        ("backend.infrastructure.legacy.research_bridge", True),
        ("backend.infrastructure.legacy.research_bridge.LegacyResearchBridge", True),
        ("backend.infrastructure.legacy.runtime_settings", True),
        ("backend.infrastructure.legacy.runtime_settings.LegacyRuntimeSettingsLoader", True),
        ("backend.infrastructure.retrieval.search", False),
    ],
)
def test_forbidden_import_prefixes_cover_backend_legacy_bridge_modules(
    module_name: str, expected: bool
) -> None:
    assert _matches_forbidden_prefix(module_name) is expected


def test_clear_rebuilt_backend_modules_evicts_bootstrap_chat_and_tasks_modules() -> None:
    module_names = (
        "backend.api.app",
        "backend.application.research_chat.service",
        "backend.application.tasks.service",
        "backend.domain.chat",
    )

    for module_name in module_names:
        importlib.import_module(module_name)
        assert module_name in sys.modules

    _clear_rebuilt_backend_modules()

    for module_name in module_names:
        assert module_name not in sys.modules


def test_backend_bootstrap_create_app_does_not_import_legacy_bridge_modules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_rebuilt_backend_modules()
    _block_legacy_imports(monkeypatch)

    assert "backend.api.app" not in sys.modules
    app_module = importlib.import_module("backend.api.app")
    app = app_module.create_app()

    assert app.state.container is not None
    _assert_legacy_modules_absent()


def test_backend_chat_and_tasks_routes_do_not_import_legacy_bridge_modules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_rebuilt_backend_modules()
    _block_legacy_imports(monkeypatch)

    assert "backend.api.app" not in sys.modules
    app_module = importlib.import_module("backend.api.app")
    deps_module = importlib.import_module("backend.api.deps")
    chat_dto_module = importlib.import_module("backend.application.research_chat.dto")
    chat_domain_module = importlib.import_module("backend.domain.chat")

    class StubChatService:
        def run(self, request):
            answer = chat_domain_module.ResearchAnswer(
                result={"answer": f"reply:{request.query}"}
            )
            return chat_dto_module.ResearchChatResult(answer=answer)

    class StubTasksService:
        def run(self, *, query, mode, history, session_id, user_id):
            return {
                "task_type": "fact_qa",
                "plan": {},
                "result": {"answer": f"reply:{query}"},
                "citations": [],
                "trust_report": None,
                "traces": [],
                "graph_rag": None,
                "crag": None,
                "self_rag": None,
                "llm_judge": None,
            }

    app = app_module.create_app()
    app.dependency_overrides[deps_module.get_research_chat_service] = lambda: StubChatService()
    app.dependency_overrides[deps_module.get_tasks_service] = lambda: StubTasksService()
    client = TestClient(app)

    chat_response = client.post("/chat", json={"query": "hello"})
    tasks_response = client.post("/tasks/run", json={"query": "hello"})

    assert chat_response.status_code == 200
    assert chat_response.json()["result"] == {"answer": "reply:hello"}
    assert tasks_response.status_code == 200
    assert tasks_response.json()["result"] == {"answer": "reply:hello"}
    _assert_legacy_modules_absent()
