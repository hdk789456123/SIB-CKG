from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

import pytest

from backend.domain.chat import TaskType
from backend.infrastructure.research.planning import PlannerService
from backend.infrastructure.tools.graph_tool import GraphQueryTool, run_sync, template_fallback
from backend.workflows.research.contracts import RetrievedContext
from backend.workflows.research.nodes.graph_query import (
    GraphQueryResult,
    make_graph_query_node,
    row_to_document,
)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Which O3 layered oxides deliver more than 150 mAh/g at 1C?", TaskType.QUANTITATIVE),
        ("容量超过150 mAh/g的聚阴离子材料有哪些", TaskType.QUANTITATIVE),
        ("Top 5 materials by capacity retention after 500 cycles", TaskType.QUANTITATIVE),
        ("Compare NFM and NVP capacity above 100 mAh/g", TaskType.COMPARISON),  # comparison wins
        ("Why does P2-type Na0.67MnO2 suffer Jahn-Teller distortion?", TaskType.FACT_QA),
        ("Summarize air-stability strategies", TaskType.SUMMARY),
    ],
)
def test_planner_heuristic_detects_quantitative_questions(query: str, expected: TaskType) -> None:
    planner = PlannerService.__new__(PlannerService)
    assert planner._classify_task(query) is expected
    plan = planner._heuristic_plan(query)
    assert plan.task_type is expected and plan.sub_tasks and plan.expected_output_format


@dataclass
class _Plan:
    task_type: TaskType


class _Tool:
    def __init__(self, result: GraphQueryResult | Exception) -> None:
        self.result = result
        self.questions: list[str] = []

    def query(self, question: str) -> GraphQueryResult:
        self.questions.append(question)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


ROW = {
    "material": "NMZMO",
    "property": "specific_capacity",
    "value": 233.0,
    "unit": "mAh/g",
    "c_rate": 0.1,
    "voltage_low_V": 1.5,
    "voltage_high_V": 4.5,
    "paper_id": "P005",
    "paper_title": "Synergistic activation of anionic redox",
    "evidence": ["delivers 233 mAh/g at 0.1 C"],
}


def _state(task_type: TaskType) -> dict[str, Any]:
    return {"query": "q", "plan_draft": _Plan(task_type), "retrieved_context": RetrievedContext(), "traces": []}


def test_row_to_document_keeps_conditions_and_citation_metadata() -> None:
    document = row_to_document(ROW, 0, "text2cypher")
    assert "233.0 mAh/g" in document.page_content and "0.1 C" in document.page_content
    assert "1.5 V (low)" in document.page_content and "delivers 233 mAh/g" in document.page_content
    assert document.metadata["display_name"] == "Synergistic activation of anionic redox"
    assert document.metadata["retrieval_channel"] == "graph_query"


def test_node_adds_documents_only_for_quantitative_plans() -> None:
    tool = _Tool(GraphQueryResult("ok", [ROW], "MATCH ...", "text2cypher"))
    node = make_graph_query_node(tool)
    assert node(_state(TaskType.FACT_QA)) == {} and tool.questions == []
    update = node(_state(TaskType.QUANTITATIVE))  # type: ignore[arg-type]
    context = update["retrieved_context"]
    assert len(context.documents) == 1 and context.retrieved_by_tool["graph_query"] == context.documents
    assert update["traces"][-1]["detail"] == "status=ok, method=text2cypher, rows=1"


def test_node_survives_tool_failure_and_empty_result() -> None:
    failed = make_graph_query_node(_Tool(RuntimeError("db down")))(_state(TaskType.QUANTITATIVE))  # type: ignore[arg-type]
    assert "retrieved_context" not in failed and "failed:RuntimeError" in failed["traces"][-1]["detail"]
    empty = make_graph_query_node(_Tool(GraphQueryResult("empty")))(_state(TaskType.QUANTITATIVE))  # type: ignore[arg-type]
    assert "retrieved_context" not in empty
    assert make_graph_query_node(None)(_state(TaskType.QUANTITATIVE)) == {}  # type: ignore[arg-type]


def test_template_fallback_extracts_property_family_and_threshold() -> None:
    name, params = template_fallback("层状氧化物容量超过150 mAh/g的材料")
    assert name == "filter_by_value_and_condition"
    assert params["property"] == "specific_capacity" and params["min_value"] == 150.0
    assert params["family"] == "layered_oxide"
    name, params = template_fallback("best capacity retention among polyanion cathodes")
    assert name == "top_materials" and params["property"] == "capacity_retention" and params["family"] == "polyanion"


@dataclass
class _Reader:
    rows: list[dict[str, Any]]
    calls: list[dict[str, Any] | None] = field(default_factory=list)

    def read(self, cypher: str, parameters: dict[str, Any] | None = None, *, timeout_s: float = 10.0) -> list[dict[str, Any]]:
        self.calls.append(parameters)
        return self.rows


def test_tool_falls_back_to_template_when_text2cypher_fails() -> None:
    class _Failing:
        async def run(self, question: str) -> Any:
            return type("R", (), {"status": "rejected", "rows": [], "cypher": None})()

    reader = _Reader([ROW])
    result = GraphQueryTool(_Failing(), reader).query("capacity above 150 mAh/g")  # type: ignore[arg-type]
    assert result.method == "template:filter_by_value_and_condition" and result.rows == [ROW]
    assert reader.calls[0] is not None and reader.calls[0]["min_value"] == 150.0


def test_run_sync_works_inside_a_running_loop() -> None:
    async def _value() -> int:
        return 7

    async def _outer() -> int:
        return run_sync(_value())

    assert asyncio.run(_outer()) == 7


class _FakeStructured:
    def __init__(self, task_type: TaskType) -> None:
        self.task_type = task_type

    def invoke(self, messages):  # type: ignore[no-untyped-def]
        from backend.infrastructure.research.planning import PlanSchema

        return PlanSchema(task_type=self.task_type, retrieval_focus=["text"], entities=["NVP"])


class _FakeModel:
    def __init__(self, task_type: TaskType) -> None:
        self.task_type = task_type

    def with_structured_output(self, schema):  # type: ignore[no-untyped-def]
        return _FakeStructured(self.task_type)


class _Registry:
    def __init__(self, task_type: TaskType) -> None:
        self.task_type = task_type

    def is_configured(self, role) -> bool:  # type: ignore[no-untyped-def]
        return True

    def get(self, role, **options):  # type: ignore[no-untyped-def]
        return _FakeModel(self.task_type)


def test_llm_planner_path_upgrades_threshold_questions_but_respects_other_types() -> None:
    query = "Which cathodes exceed 150 mAh/g at 1C?"
    upgraded = PlannerService(_Registry(TaskType.FACT_QA)).plan(query=query, messages=[])  # type: ignore[arg-type]
    assert upgraded.task_type is TaskType.QUANTITATIVE and upgraded.retrieval_focus == ["text"]
    assert upgraded.expected_output_format == "quantitative_table" and upgraded.entities == ["NVP"]
    kept = PlannerService(_Registry(TaskType.COMPARISON)).plan(query=query, messages=[])  # type: ignore[arg-type]
    assert kept.task_type is TaskType.COMPARISON  # a deliberate non-default choice is not overridden
    plain = PlannerService(_Registry(TaskType.FACT_QA)).plan(query="Why does Na0.67MnO2 distort?", messages=[])  # type: ignore[arg-type]
    assert plain.task_type is TaskType.FACT_QA


def test_planner_prompt_defines_the_quantitative_type() -> None:
    from backend.infrastructure.ai.prompts import PLANNER_SYSTEM_PROMPT

    assert "quantitative_query" in PLANNER_SYSTEM_PROMPT
