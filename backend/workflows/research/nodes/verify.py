from __future__ import annotations

import inspect
from typing import Any, cast

from backend.workflows.research.contracts import ResearchPlanDraft, VerifierPort, append_trace
from backend.workflows.research.state import ResearchGraphState


def _accepts_mcp_observations(verifier: VerifierPort) -> bool:
    try:
        parameters = inspect.signature(verifier.verify).parameters
    except (TypeError, ValueError):
        return True
    return "mcp_observations" in parameters or any(
        parameter.kind is inspect.Parameter.VAR_KEYWORD
        for parameter in parameters.values()
    )


def make_verify_node(verifier: VerifierPort):
    def verify(state: ResearchGraphState) -> dict[str, object]:
        answer_draft = state.get("answer_draft")
        retrieved_context = state.get("retrieved_context")
        plan = cast(ResearchPlanDraft | None, state.get("plan_draft"))
        if answer_draft is None or retrieved_context is None:
            raise ValueError("Answer must run before verify.")
        if plan is None:
            raise ValueError("Planner must run before verify.")
        verify_kwargs: dict[str, Any] = {
            "query": state.get("query", ""),
            "answer": answer_draft,
            "retrieved": retrieved_context,
            "plan": plan,
            "mode": state.get("mode"),
        }
        if _accepts_mcp_observations(verifier):
            verify_kwargs["mcp_observations"] = list(state.get("mcp_observations") or [])
        outcome = cast(Any, verifier.verify)(**verify_kwargs)
        next_answer = outcome.revised_answer or answer_draft
        next_retrieved = outcome.refined_retrieved or retrieved_context
        judge_mode = outcome.trust_report.judge_mode if outcome.trust_report else "none"
        confidence = outcome.trust_report.confidence if outcome.trust_report else None
        return {
            "answer_draft": next_answer,
            "retrieved_context": next_retrieved,
            "result": dict(next_answer.result),
            "trust_report": outcome.trust_report.model_dump(mode="python")
            if outcome.trust_report
            else None,
            "crag": outcome.crag.to_payload() if outcome.crag else None,
            "self_rag": [reflection.to_payload() for reflection in outcome.self_rag],
            "llm_judge": [verdict.model_dump(mode="python") for verdict in outcome.llm_judge],
            "traces": append_trace(
                state.get("traces"),
                name="verify",
                detail=f"judge_mode={judge_mode}, confidence={confidence if confidence is not None else 'n/a'}",
            ),
        }

    return verify
