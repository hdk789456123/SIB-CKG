from __future__ import annotations

import logging

from langchain.messages import AIMessage, HumanMessage, SystemMessage

from backend.domain.cathode_taxonomy import (
    SHARED_VISUAL_TRACEABILITY_HINTS,
    TRACEABILITY_HINTS,
    VISUAL_QUERY_HINTS,
)
from backend.domain.chat import TaskType
from backend.infrastructure.ai.chat_models import ChatRole
from backend.infrastructure.research.planning import PlannerService, PlanSchema


class DummyStructuredModel:
    def __init__(self, response: object, *, should_raise: bool = False) -> None:
        self._response = response
        self._should_raise = should_raise
        self.invocations: list[object] = []

    def invoke(self, messages: object) -> object:
        self.invocations.append(messages)
        if self._should_raise:
            raise RuntimeError("invoke failed")
        return self._response


class DummyChatModel:
    def __init__(self, structured_model: DummyStructuredModel) -> None:
        self.structured_model = structured_model
        self.structured_schema: object | None = None

    def with_structured_output(self, schema: object) -> DummyStructuredModel:
        self.structured_schema = schema
        return self.structured_model


class DummyRegistry:
    def __init__(self, model: DummyChatModel, *, enabled: bool = True) -> None:
        self.model = model
        self.enabled = enabled
        self.roles: list[ChatRole] = []

    def is_configured(self, role: ChatRole) -> bool:
        return self.enabled

    def get(self, role: ChatRole, **options: object) -> DummyChatModel:
        self.roles.append(role)
        return self.model


def test_planner_prefers_fast_structured_output() -> None:
    structured = DummyStructuredModel(
        {
            "task_type": "summary",
            "sub_tasks": ["collect evidence"],
            "retrieval_focus": ["text"],
            "expected_output_format": "structured_summary",
            "entities": [],
        }
    )
    registry = DummyRegistry(DummyChatModel(structured))
    service = PlannerService(registry)

    plan = service.plan(query="Summarize sodium-ion cathodes", messages=[])

    assert registry.roles == [ChatRole.FAST]
    assert registry.model.structured_schema is PlanSchema
    assert isinstance(plan, PlanSchema)
    assert plan.task_type is TaskType.SUMMARY
    assert plan.sub_tasks == ["collect evidence"]


def test_planner_appends_current_query_when_history_does_not_include_it() -> None:
    structured = DummyStructuredModel(
        {
            "task_type": "fact_qa",
            "sub_tasks": ["collect evidence"],
            "retrieval_focus": ["text"],
            "expected_output_format": "answer",
            "entities": [],
        }
    )
    registry = DummyRegistry(DummyChatModel(structured))
    service = PlannerService(registry)

    service.plan(
        query="latest query",
        messages=[
            SystemMessage(content="existing system"),
            AIMessage(content="prior response"),
        ],
    )

    sent_messages = structured.invocations[0]
    assert isinstance(sent_messages, list)
    assert isinstance(sent_messages[-1], HumanMessage)
    assert sent_messages[-1].content == "latest query"


def test_planner_does_not_duplicate_current_query_if_latest_human_matches() -> None:
    structured = DummyStructuredModel(
        {
            "task_type": "fact_qa",
            "sub_tasks": ["collect evidence"],
            "retrieval_focus": ["text"],
            "expected_output_format": "answer",
            "entities": [],
        }
    )
    registry = DummyRegistry(DummyChatModel(structured))
    service = PlannerService(registry)

    service.plan(
        query="same query",
        messages=[
            AIMessage(content="prior response"),
            HumanMessage(content="same query"),
        ],
    )

    sent_messages = structured.invocations[0]
    assert isinstance(sent_messages, list)
    matched_human = [
        message
        for message in sent_messages
        if isinstance(message, HumanMessage) and message.content == "same query"
    ]
    assert len(matched_human) == 1


def test_planner_falls_back_when_structured_invoke_fails_and_logs_warning(caplog) -> None:
    structured = DummyStructuredModel({}, should_raise=True)
    registry = DummyRegistry(DummyChatModel(structured))
    service = PlannerService(registry)

    with caplog.at_level(logging.WARNING):
        plan = service.plan(query="Compare Na layered oxide vs PBA", messages=[])

    assert plan.task_type is TaskType.COMPARISON
    assert plan.expected_output_format == "comparison_report"
    assert len(plan.sub_tasks) > 0
    assert "Structured planner failed" in caplog.text


def test_planner_uses_heuristic_without_warning_when_fast_model_is_not_configured(caplog) -> None:
    structured = DummyStructuredModel({})
    registry = DummyRegistry(DummyChatModel(structured), enabled=False)
    service = PlannerService(registry)

    with caplog.at_level(logging.WARNING):
        plan = service.plan(query="Summarize sodium-ion cathodes", messages=[])

    assert plan.task_type is TaskType.SUMMARY
    assert plan.expected_output_format == "structured_summary"
    assert registry.roles == []
    assert "Structured planner failed" not in caplog.text


def test_planner_report_pattern_does_not_misclassify_plain_report_verb() -> None:
    structured = DummyStructuredModel({})
    registry = DummyRegistry(DummyChatModel(structured), enabled=False)
    service = PlannerService(registry)

    plan = service.plan(query="report a capacity of NaMnO2", messages=[])

    assert plan.task_type is TaskType.FACT_QA


def test_planner_heuristic_prioritizes_visual_evidence_for_curve_queries() -> None:
    structured = DummyStructuredModel({})
    registry = DummyRegistry(DummyChatModel(structured), enabled=False)
    service = PlannerService(registry)

    plan = service.plan(query="请解释层状氧化物高压充放电曲线的平台衰减", messages=[])

    assert plan.retrieval_focus[:3] == ["figure", "table", "text"]
    assert any("layered oxide" in entity.lower() for entity in plan.entities)


def test_planner_heuristic_prioritizes_traceability_for_source_queries() -> None:
    structured = DummyStructuredModel({})
    registry = DummyRegistry(DummyChatModel(structured), enabled=False)
    service = PlannerService(registry)

    plan = service.plan(query="Na3V2(PO4)3 循环稳定性的证据来自哪一页哪张图？", messages=[])

    assert plan.retrieval_focus[:3] == ["text", "table", "figure"]
    assert any("Na3V2(PO4)3" in entity for entity in plan.entities)


def test_cathode_taxonomy_centralizes_shared_visual_traceability_tokens() -> None:
    assert "figure" in SHARED_VISUAL_TRACEABILITY_HINTS
    assert "图" in SHARED_VISUAL_TRACEABILITY_HINTS
    assert "figure" not in VISUAL_QUERY_HINTS
    assert "图" not in VISUAL_QUERY_HINTS
    assert "figure" not in TRACEABILITY_HINTS
    assert "图" not in TRACEABILITY_HINTS


def test_planner_heuristic_prefers_traceability_when_visual_and_source_hints_overlap() -> None:
    structured = DummyStructuredModel({})
    registry = DummyRegistry(DummyChatModel(structured), enabled=False)
    service = PlannerService(registry)

    plan = service.plan(query="请根据第3页图4的充放电曲线解释层状氧化物平台衰减的证据", messages=[])

    assert plan.retrieval_focus[:3] == ["text", "table", "figure"]
    assert any("layered oxide" in entity.lower() for entity in plan.entities)
