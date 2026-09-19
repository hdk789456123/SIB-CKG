from __future__ import annotations

import builtins
import importlib
import sys
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import pytest

from backend.application.research_chat.dto import ResearchChatRequest
from backend.domain.chat import TaskType
from backend.workflows.research.contracts import (
    AnswerDraft,
    RetrievedContext,
    VerificationOutcome,
)

if TYPE_CHECKING:
    from backend.application.research_chat.service import ResearchChatService

_LEGACY_PACKAGE = "sib_" "rag_studio"
_LEGACY_SRC_PACKAGE = f"{_LEGACY_PACKAGE}.src.{_LEGACY_PACKAGE}"
_FORBIDDEN_IMPORT_PREFIXES = (
    f"{_LEGACY_PACKAGE}.workflows.research_agent_graph",
    f"{_LEGACY_PACKAGE}.agents",
    f"{_LEGACY_SRC_PACKAGE}.workflows.research_agent_graph",
    f"{_LEGACY_SRC_PACKAGE}.agents",
)

_REBUILT_CHAT_MODULE_PREFIXES = (
    "backend.workflows.research.graph",
    "backend.workflows.research.nodes",
    "backend.application.research_chat.service",
    "backend.application.research_chat.presenter",
    "backend.application.research_chat.events",
)


@dataclass(slots=True)
class _StubPlan:
    task_type: TaskType = TaskType.FACT_QA
    sub_tasks: list[str] = field(default_factory=lambda: ["检索证据"])
    retrieval_focus: list[str] = field(default_factory=lambda: ["text"])
    expected_output_format: str = "answer"
    entities: list[str] = field(default_factory=list)


class _StubPlanner:
    def plan(self, *, query: str, messages: list[Any]) -> _StubPlan:
        return _StubPlan()


class _StubRetriever:
    def retrieve(self, *, query: str, plan: _StubPlan, mode: str | None = None) -> RetrievedContext:
        return RetrievedContext(documents=[], citations=[])


class _StubAnswerer:
    def answer(
        self,
        *,
        query: str,
        plan: _StubPlan,
        retrieved: RetrievedContext,
        messages: list[Any],
        memory_context: str = "",
        evidence_policy: dict[str, Any] | None = None,
        mcp_observations: list[dict[str, Any]] | None = None,
        on_token=None,
    ) -> AnswerDraft:
        assert evidence_policy is None or isinstance(evidence_policy, dict)
        assert mcp_observations is None or isinstance(mcp_observations, list)
        if on_token is not None:
            on_token("reply:")
        return AnswerDraft(text="reply:test", result={"answer": "reply:test"})


class _StubVerifier:
    def verify(
        self,
        *,
        query: str,
        answer: AnswerDraft,
        retrieved: RetrievedContext,
        plan: _StubPlan | None = None,
        mode: str | None = None,
    ) -> VerificationOutcome:
        return VerificationOutcome()


def _matches_forbidden_prefix(module_name: str) -> bool:
    return any(
        module_name == prefix or module_name.startswith(f"{prefix}.")
        for prefix in _FORBIDDEN_IMPORT_PREFIXES
    )


def _assert_not_legacy_module(module_name: str) -> None:
    if _matches_forbidden_prefix(module_name):
        raise AssertionError(f"legacy module import blocked: {module_name}")


def _clear_rebuilt_chat_modules() -> None:
    for module_name in list(sys.modules):
        if any(
            module_name == prefix or module_name.startswith(f"{prefix}.")
            for prefix in _REBUILT_CHAT_MODULE_PREFIXES
        ):
            sys.modules.pop(module_name, None)


def _block_legacy_imports(monkeypatch) -> None:
    for module_name in list(sys.modules):
        if _matches_forbidden_prefix(module_name):
            sys.modules.pop(module_name)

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


def _build_service() -> ResearchChatService:
    _clear_rebuilt_chat_modules()

    workflow_module = importlib.import_module("backend.workflows.research.graph")
    service_module = importlib.import_module("backend.application.research_chat.service")
    workflow_cls = workflow_module.ResearchWorkflow
    service_cls = service_module.ResearchChatService

    workflow = workflow_cls(
        planner=_StubPlanner(),
        retriever=_StubRetriever(),
        answerer=_StubAnswerer(),
        verifier=_StubVerifier(),
    )
    return service_cls(workflow)


def _assert_legacy_modules_absent() -> None:
    assert not any(_matches_forbidden_prefix(name) for name in sys.modules)


@pytest.mark.parametrize(
    ("module_name", "expected"),
    [
        (f"{_LEGACY_PACKAGE}.workflows.research_agent_graph", True),
        (f"{_LEGACY_PACKAGE}.workflows.research_agent_graph.runner", True),
        (f"{_LEGACY_PACKAGE}.agents", True),
        (f"{_LEGACY_PACKAGE}.agents.reporter", True),
        (f"{_LEGACY_SRC_PACKAGE}.workflows.research_agent_graph", True),
        (f"{_LEGACY_SRC_PACKAGE}.agents.planner", True),
        ("backend.workflows.research.graph", False),
    ],
)
def test_forbidden_import_prefixes_cover_legacy_equivalent_paths(
    module_name: str, expected: bool
) -> None:
    assert _matches_forbidden_prefix(module_name) is expected


def test_clear_rebuilt_chat_modules_reimports_targeted_submodules(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "backend.workflows.research.graph", object())
    monkeypatch.setitem(
        sys.modules, "backend.workflows.research.nodes.answer", object()
    )
    monkeypatch.setitem(
        sys.modules, "backend.application.research_chat.service", object()
    )
    monkeypatch.setitem(
        sys.modules, "backend.application.research_chat.presenter", object()
    )
    monkeypatch.setitem(sys.modules, "backend.domain.chat", object())

    _clear_rebuilt_chat_modules()

    assert "backend.workflows.research.graph" not in sys.modules
    assert "backend.workflows.research.nodes.answer" not in sys.modules
    assert "backend.application.research_chat.service" not in sys.modules
    assert "backend.application.research_chat.presenter" not in sys.modules
    assert "backend.domain.chat" in sys.modules


@pytest.mark.parametrize(
    ("module_name", "fromlist"),
    [
        (_LEGACY_PACKAGE, ("agents",)),
        (_LEGACY_SRC_PACKAGE, ("agents",)),
        (_LEGACY_PACKAGE, ["agents"]),
    ],
)
def test_guarded_dunder_import_blocks_legacy_fromlist(
    monkeypatch, module_name: str, fromlist: tuple[str, ...] | list[str]
) -> None:
    _block_legacy_imports(monkeypatch)

    with pytest.raises(AssertionError, match="legacy module import blocked"):
        builtins.__import__(module_name, fromlist=fromlist, level=0)


def test_rebuilt_chat_run_does_not_import_legacy_workflow_or_agents(monkeypatch) -> None:
    _block_legacy_imports(monkeypatch)
    service = _build_service()

    result = service.run(ResearchChatRequest(query="test"))

    assert result.answer.result == {"answer": "reply:test"}
    _assert_legacy_modules_absent()


def test_rebuilt_chat_stream_does_not_import_legacy_workflow_or_agents(monkeypatch) -> None:
    _block_legacy_imports(monkeypatch)
    service = _build_service()

    events = list(service.stream(ResearchChatRequest(query="test")))

    assert [event.event for event in events] == ["plan", "token", "done"]
    _assert_legacy_modules_absent()
