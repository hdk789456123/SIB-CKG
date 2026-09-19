from __future__ import annotations

import logging
from typing import Any, cast

from backend.workflows.research.contracts import RetrievedContext, append_trace
from backend.workflows.research.policies.evidence import (
    EvidencePolicySettings,
    decide_evidence_policy,
)
from backend.workflows.research.policies.retry import with_retry
from backend.workflows.research.policies.routing import should_run_mcp
from backend.workflows.research.state import ResearchGraphState

logger = logging.getLogger(__name__)


def _normalize_observation(item: Any) -> dict[str, Any]:
    if hasattr(item, "to_payload"):
        return dict(item.to_payload())
    if hasattr(item, "model_dump"):
        return dict(item.model_dump(mode="python"))
    if isinstance(item, dict):
        return dict(item)
    return {"source": "mcp", "content": str(item), "metadata": {}}


def make_mcp_node(
    mcp_runtime,
    *,
    evidence_policy_settings: EvidencePolicySettings | None = None,
):
    settings = evidence_policy_settings or EvidencePolicySettings()

    def run(state: ResearchGraphState) -> dict[str, object]:
        plan = state.get("plan_draft")
        if plan is None:
            return {
                "mcp_observations": [],
                "traces": append_trace(state.get("traces"), name="mcp", detail="skipped=no-plan"),
            }
        retrieval_focus = list(getattr(plan, "retrieval_focus", []) or [])
        enabled = bool(getattr(mcp_runtime, "enabled", True))
        evidence_policy = state.get("evidence_policy") or {}
        policy_requests_mcp = bool(
            isinstance(evidence_policy, dict) and evidence_policy.get("should_run_mcp")
        )
        has_evidence_policy = isinstance(evidence_policy, dict) and bool(evidence_policy)
        focus_requests_mcp = (
            False
            if has_evidence_policy
            else should_run_mcp(mcp_enabled=enabled, retrieval_focus=retrieval_focus)
        )
        if not enabled or not (policy_requests_mcp or focus_requests_mcp):
            focus = ",".join(retrieval_focus) or "none"
            return {
                "mcp_observations": [],
                "traces": append_trace(
                    state.get("traces"),
                    name="mcp",
                    detail=f"skipped=policy, focus={focus}, evidence_policy_run={policy_requests_mcp}",
                ),
            }
        try:
            observations = with_retry(
                lambda: mcp_runtime.collect(query=state.get("query", ""), retrieval_focus=retrieval_focus),
                attempts=2,
            )
        except Exception:
            logger.warning("MCP sidecar failed; continuing without MCP observations.", exc_info=True)
            return {
                "mcp_observations": [],
                "traces": append_trace(
                    state.get("traces"),
                    name="mcp",
                    detail="status=error, observations=0",
                    status="failed",
                ),
            }
        normalized = [_normalize_observation(item) for item in observations]
        next_policy = state.get("evidence_policy")
        retrieved = state.get("retrieved_context")
        if isinstance(next_policy, dict) and retrieved is not None:
            retrieved_context = cast(RetrievedContext, retrieved)
            next_policy = decide_evidence_policy(
                query=str(state.get("query") or ""),
                retrieved=retrieved_context,
                settings=settings,
                mcp_observations=normalized,
            ).to_payload()
        return {
            "mcp_observations": normalized,
            "evidence_policy": next_policy,
            "traces": append_trace(
                state.get("traces"),
                name="mcp",
                detail=f"status=ok, observations={len(normalized)}",
            ),
        }

    return run
