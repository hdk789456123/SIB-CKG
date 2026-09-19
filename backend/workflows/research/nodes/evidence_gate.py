from __future__ import annotations

from typing import cast

from backend.workflows.research.contracts import RetrievedContext, append_trace
from backend.workflows.research.policies.evidence import (
    EvidencePolicySettings,
    decide_evidence_policy,
)
from backend.workflows.research.state import ResearchGraphState


def make_evidence_gate_node(settings: EvidencePolicySettings):
    def evidence_gate(state: ResearchGraphState) -> dict[str, object]:
        retrieved = state.get("retrieved_context")
        if retrieved is None:
            raise ValueError("Retrieve must run before evidence_gate.")
        retrieved_context = cast(RetrievedContext, retrieved)
        decision = decide_evidence_policy(
            query=str(state.get("query") or ""),
            retrieved=retrieved_context,
            settings=settings,
            mcp_observations=list(state.get("mcp_observations") or []),
        )
        payload = decision.to_payload()
        return {
            "evidence_policy": payload,
            "traces": append_trace(
                state.get("traces"),
                name="evidence_gate",
                detail=(
                    f"mode={payload['answer_mode']}, "
                    f"local={payload['local_evidence_status']}, "
                    f"external={payload['external_evidence_status']}, "
                    f"run_mcp={payload['should_run_mcp']}"
                ),
            ),
        }

    return evidence_gate
