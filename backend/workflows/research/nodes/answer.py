from __future__ import annotations

from typing import cast

from langgraph.config import get_stream_writer

from backend.workflows.research.contracts import (
    AnswererPort,
    ResearchPlanDraft,
    append_trace,
    plan_payload_from_draft,
)
from backend.workflows.research.state import ResearchGraphState


def make_answer_node(answer_service: AnswererPort):
    def answer(state: ResearchGraphState) -> dict[str, object]:
        plan = cast(ResearchPlanDraft | None, state.get("plan_draft"))
        if plan is None:
            raise ValueError("Planner must run before answer.")

        retrieved_context = state.get("retrieved_context")
        if retrieved_context is None:
            raise ValueError("Retrieve must run before answer.")

        writer = get_stream_writer()

        def on_token(chunk: str) -> None:
            if chunk:
                writer({"event": "token", "text": chunk})

        draft = answer_service.answer(
            query=state["query"],
            plan=plan,
            retrieved=retrieved_context,
            messages=state.get("messages", []),
            memory_context=state.get("long_term_context", ""),
            evidence_policy=state.get("evidence_policy"),
            mcp_observations=list(state.get("mcp_observations") or []),
            on_token=on_token,
        )

        result_keys = ",".join(sorted(draft.result.keys())) or "none"
        return {
            "answer_draft": draft,
            "task_type": plan.task_type.value,
            "plan": plan_payload_from_draft(plan),
            "result": dict(draft.result),
            "citations": [citation.model_dump(mode="python") for citation in retrieved_context.citations],
            "traces": append_trace(
                state.get("traces"),
                name="answer",
                detail=f"result_keys={result_keys}",
            ),
        }

    return answer
