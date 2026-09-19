from __future__ import annotations

from typing import cast

from backend.workflows.research.contracts import ResearchPlanDraft, RetrieverPort, append_trace
from backend.workflows.research.state import ResearchGraphState


def make_retrieve_node(retrieval_service: RetrieverPort):
    def retrieve(state: ResearchGraphState) -> dict[str, object]:
        plan = cast(ResearchPlanDraft | None, state.get("plan_draft"))
        if plan is None:
            raise ValueError("Planner must run before retrieve.")
        retrieved = retrieval_service.retrieve(
            query=state["query"],
            plan=plan,
            mode=state.get("mode"),
        )
        effective_mode = state.get("mode") or "default"
        return {
            "retrieved_context": retrieved,
            "traces": append_trace(
                state.get("traces"),
                name="retrieve",
                detail=f"mode={effective_mode}, documents={len(retrieved.documents)}",
            )
        }

    return retrieve
