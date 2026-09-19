from __future__ import annotations

from langgraph.config import get_stream_writer

from backend.workflows.research.contracts import PlannerPort, append_trace, plan_payload_from_draft
from backend.workflows.research.state import ResearchGraphState


def make_planner_node(planner_service: PlannerPort):
    def planner(state: ResearchGraphState) -> dict[str, object]:
        plan = planner_service.plan(query=state["query"], messages=state.get("messages", []))

        writer = get_stream_writer()
        writer({"event": "plan", "data": plan_payload_from_draft(plan)})
        return {
            "plan_draft": plan,
            "traces": append_trace(
                state.get("traces"),
                name="planner",
                detail=f"task_type={plan.task_type.value}, focus={','.join(plan.retrieval_focus)}",
            ),
        }

    return planner
