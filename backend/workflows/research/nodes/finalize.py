from __future__ import annotations

from typing import cast

from langchain.messages import AIMessage

from backend.domain.chat import ChatPlan, ChatTrace, ResearchAnswer, TaskType
from backend.domain.trust import TrustReport
from backend.workflows.research.contracts import ResearchPlanDraft, normalize_trace_payloads
from backend.workflows.research.state import ResearchGraphState


def _primary_text_from_result(result: dict[str, object], fallback: str) -> str:
    for key in ("answer", "summary", "comparison"):
        value = result.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return fallback


def make_finalize_node():
    def finalize(state: ResearchGraphState) -> dict[str, object]:
        plan = cast(ResearchPlanDraft | None, state.get("plan_draft"))
        retrieved = state.get("retrieved_context")
        answer = state.get("answer_draft")
        if plan is None or retrieved is None or answer is None:
            raise ValueError("Finalize requires plan_draft, retrieved_context, and answer_draft.")

        trust = state.get("trust_report")
        trust_report: TrustReport | None
        if isinstance(trust, TrustReport):
            trust_report = trust
        elif isinstance(trust, dict):
            trust_report = TrustReport.model_validate(trust)
        else:
            trust_report = None

        if retrieved.graph_rag is not None and not retrieved.graph_rag.is_empty():
            graph_rag = retrieved.graph_rag.to_payload()
        else:
            graph_rag = None

        trace_models = [ChatTrace.model_validate(item) for item in normalize_trace_payloads(state.get("traces"))]
        evidence_policy = state.get("evidence_policy") if isinstance(state.get("evidence_policy"), dict) else None
        final_result = dict(answer.result)
        if state.get("answer_retry") is not None:
            final_result["answer_retry"] = dict(state["answer_retry"])
            final_result["verification_attempts"] = list(state.get("verification_attempts") or [])
            final_result["retry_failure"] = dict(state.get("retry_failure") or {})
        final_answer = ResearchAnswer(
            task_type=TaskType(plan.task_type),
            plan=ChatPlan(
                sub_tasks=list(plan.sub_tasks),
                retrieval_focus=list(plan.retrieval_focus),
                expected_output_format=plan.expected_output_format,
                entities=list(plan.entities),
            ),
            result=final_result,
            citations=list(retrieved.citations),
            trust_report=trust_report,
            traces=trace_models,
            evidence_policy=dict(evidence_policy) if evidence_policy is not None else None,
            graph_rag=graph_rag,
            crag=state.get("crag"),
            self_rag=state.get("self_rag"),
            llm_judge=state.get("llm_judge"),
        )
        return {
            "final_answer": final_answer,
            "messages": [AIMessage(content=_primary_text_from_result(final_result, answer.text))],
            "graph_rag": graph_rag,
            "crag": state.get("crag"),
            "self_rag": state.get("self_rag"),
            "llm_judge": state.get("llm_judge"),
            "traces": [trace.model_dump(mode="python") for trace in trace_models],
        }

    return finalize
