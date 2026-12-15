from __future__ import annotations

import logging
import re
from typing import Annotated, Any

from langchain.messages import HumanMessage, SystemMessage
from langchain_core.messages import BaseMessage
from pydantic import BaseModel, Field

from backend.domain.cathode_taxonomy import (
    CATHODE_FAMILY_ALIASES,
    SHARED_VISUAL_TRACEABILITY_HINTS,
    TRACEABILITY_HINTS,
    VISUAL_QUERY_HINTS,
)
from backend.domain.chat import TaskType
from backend.domain.query_intent import is_quantitative_query
from backend.infrastructure.ai.chat_models import ChatModelRegistry, ChatRole
from backend.infrastructure.ai.model_usage import invoke_structured_observed
from backend.infrastructure.ai.prompts import PLANNER_SYSTEM_PROMPT
from backend.infrastructure.diagnostics import report_degradation

logger = logging.getLogger(__name__)

_COMPARE_PATTERN = re.compile(r"比较|对比|versus|vs\.?|compare", re.IGNORECASE)
_SUMMARY_PATTERN = re.compile(r"汇总|整理|总结|归纳|summary|summarize", re.IGNORECASE)
_REPORT_PATTERN = re.compile(
    r"报告|调研|综述"
    r"|(?<!\w)review(?!\s+(?:of|the|a|an)\s+\d)"
    r"|(?<![a-z])report(?:\s+(?:on|for|about|of))|\breport\s*$",
    re.IGNORECASE,
)
_ENTITY_SPLIT_PATTERN = re.compile(r"比较|对比|vs\.?|versus|和|与", re.IGNORECASE)

_TASK_SUBTASKS: dict[TaskType, list[str]] = {
    TaskType.FACT_QA: [
        "Retrieve the most relevant evidence",
        "Synthesize a concise answer",
    ],
    TaskType.COMPARISON: [
        "Identify the compared entities",
        "Retrieve evidence for each entity",
        "Produce a side-by-side comparison",
    ],
    TaskType.SUMMARY: [
        "Retrieve broad supporting evidence",
        "Group findings by key themes",
        "Produce a structured summary",
    ],
    TaskType.REPORT: [
        "Collect multi-source evidence",
        "Organize findings by sections",
        "Draft a concise report",
    ],
    TaskType.QUANTITATIVE: [
        "Translate the question into a structured graph query",
        "Retrieve matching measurements with their test conditions",
        "Report values with conditions and cite the source evidence",
    ],
}

_RETRIEVAL_FOCUS: dict[TaskType, list[str]] = {
    TaskType.FACT_QA: ["text", "table", "figure", "equation"],
    TaskType.COMPARISON: ["table", "text", "figure"],
    TaskType.SUMMARY: ["table", "text", "equation"],
    TaskType.REPORT: ["text", "table", "figure", "equation"],
    TaskType.QUANTITATIVE: ["table", "text"],
}

_OUTPUT_FORMAT: dict[TaskType, str] = {
    TaskType.FACT_QA: "answer",
    TaskType.COMPARISON: "comparison_report",
    TaskType.SUMMARY: "structured_summary",
    TaskType.REPORT: "report_brief",
    TaskType.QUANTITATIVE: "quantitative_table",
}


def _query_has_any_hint(query: str, hints: tuple[str, ...]) -> bool:
    lowered = query.lower()
    return any(hint.lower() in lowered for hint in hints)


def _classify_retrieval_intent(query: str) -> str | None:
    """Prefer traceability when source lookup and visual interpretation cues overlap."""

    has_visual = _query_has_any_hint(query, VISUAL_QUERY_HINTS) or _query_has_any_hint(
        query, SHARED_VISUAL_TRACEABILITY_HINTS
    )
    has_traceability = _query_has_any_hint(query, TRACEABILITY_HINTS) or _query_has_any_hint(
        query, SHARED_VISUAL_TRACEABILITY_HINTS
    )

    if has_traceability:
        return "traceability"
    if has_visual:
        return "visual"
    return None


def _normalized_cathode_entities(query: str) -> list[str]:
    lowered = query.lower()
    entities: list[str] = []
    for canonical, aliases in CATHODE_FAMILY_ALIASES.items():
        if any(alias.lower() in lowered for alias in aliases):
            entities.append(canonical)
    formula_matches = re.findall(r"\bNa[A-Za-z0-9().+\-]*\b", query)
    entities.extend(formula_matches)
    return list(dict.fromkeys(entities))[:5]


class PlanSchema(BaseModel):
    task_type: TaskType = TaskType.FACT_QA
    sub_tasks: list[Annotated[str, Field(max_length=80)]] = Field(default_factory=list, max_length=3)
    retrieval_focus: list[str] = Field(default_factory=list, max_length=4)
    expected_output_format: str = Field(default="answer", max_length=40)
    entities: list[str] = Field(default_factory=list, max_length=5)


class PlannerService:
    def __init__(self, chat_models: ChatModelRegistry) -> None:
        self._chat_models = chat_models

    def plan(self, *, query: str, messages: list[Any]) -> PlanSchema:
        if not self._chat_models.is_configured(ChatRole.FAST):
            return self._heuristic_plan(query)

        try:
            model = self._chat_models.get(ChatRole.FAST, max_tokens=1500, disable_thinking=True)
            response = invoke_structured_observed(
                model,
                PlanSchema,
                self._build_messages(query=query, messages=messages),
                component="planner",
            )
            return self._enforce_quantitative(query, PlanSchema.model_validate(response))
        except Exception as error:
            report_degradation("planner", "structured_planning_failed", error)
            logger.warning(
                "Structured planner failed; falling back to heuristic plan.",
                exc_info=True,
            )
            return self._heuristic_plan(query)

    def _enforce_quantitative(self, query: str, plan: PlanSchema) -> PlanSchema:
        """The model often answers 'fact_qa' for threshold questions; the rule is more reliable."""
        if plan.task_type is TaskType.FACT_QA and is_quantitative_query(query):
            return plan.model_copy(
                update={
                    "task_type": TaskType.QUANTITATIVE,
                    "sub_tasks": _TASK_SUBTASKS[TaskType.QUANTITATIVE],
                    "expected_output_format": _OUTPUT_FORMAT[TaskType.QUANTITATIVE],
                    "retrieval_focus": plan.retrieval_focus
                    or _RETRIEVAL_FOCUS[TaskType.QUANTITATIVE],
                }
            )
        return plan

    def _build_messages(self, *, query: str, messages: list[Any]) -> list[BaseMessage]:
        retained_messages = [message for message in messages if isinstance(message, BaseMessage)]

        if not self._is_latest_query_message(retained_messages, query):
            retained_messages.append(HumanMessage(content=query))

        return [SystemMessage(content=PLANNER_SYSTEM_PROMPT), *retained_messages]

    def _is_latest_query_message(self, messages: list[BaseMessage], query: str) -> bool:
        if not messages:
            return False
        latest = messages[-1]
        if not isinstance(latest, HumanMessage):
            return False
        latest_content = latest.content if isinstance(latest.content, str) else str(latest.content)
        return latest_content.strip() == query.strip()

    def _heuristic_plan(self, query: str) -> PlanSchema:
        task_type = self._classify_task(query)
        return PlanSchema(
            task_type=task_type,
            sub_tasks=_TASK_SUBTASKS[task_type],
            retrieval_focus=self._resolve_retrieval_focus(query, task_type),
            expected_output_format=_OUTPUT_FORMAT[task_type],
            entities=self._extract_entities(query, task_type),
        )

    def _classify_task(self, query: str) -> TaskType:
        if _COMPARE_PATTERN.search(query):
            return TaskType.COMPARISON
        if _SUMMARY_PATTERN.search(query):
            return TaskType.SUMMARY
        if _REPORT_PATTERN.search(query):
            return TaskType.REPORT
        if is_quantitative_query(query):
            return TaskType.QUANTITATIVE
        return TaskType.FACT_QA

    def _resolve_retrieval_focus(self, query: str, task_type: TaskType) -> list[str]:
        retrieval_intent = _classify_retrieval_intent(query)
        if retrieval_intent == "traceability":
            return ["text", "table", "figure"]
        if retrieval_intent == "visual":
            return ["figure", "table", "text"]
        return _RETRIEVAL_FOCUS[task_type]

    def _extract_entities(self, query: str, task_type: TaskType) -> list[str]:
        base = _normalized_cathode_entities(query)
        if task_type is TaskType.COMPARISON:
            pieces = [piece.strip(" ，,。.?？") for piece in _ENTITY_SPLIT_PATTERN.split(query)]
            base.extend(piece for piece in pieces if piece and len(piece) > 1)
        return list(dict.fromkeys(base))[:5]
