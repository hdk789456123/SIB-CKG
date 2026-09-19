from __future__ import annotations

import logging

from backend.domain.chat import ResearchAnswer
from backend.workflows.research.contracts import MemoryPort
from backend.workflows.research.state import ResearchGraphState

logger = logging.getLogger(__name__)


def make_load_memory_node(memory: MemoryPort):
    def load_memory(state: ResearchGraphState) -> dict[str, object]:
        user_id = (state.get("user_id") or "").strip()
        if not user_id:
            return {"long_term_memories": [], "long_term_context": ""}

        try:
            loaded = memory.load_for_prompt(user_id=user_id)
        except Exception:
            logger.exception("Failed to load long-term memory context")
            return {"long_term_memories": [], "long_term_context": ""}

        return {
            "long_term_memories": list(loaded.memories),
            "long_term_context": loaded.prompt_text,
        }

    return load_memory


def make_remember_memory_node(memory: MemoryPort):
    def remember_memory(state: ResearchGraphState) -> dict[str, object]:
        user_id = (state.get("user_id") or "").strip()
        final_answer = state.get("final_answer")
        if not user_id or not isinstance(final_answer, ResearchAnswer):
            return {}

        try:
            memory.remember_answer(
                user_id=user_id,
                query=state.get("query", ""),
                answer=final_answer,
                trust_report=final_answer.trust_report,
            )
        except Exception:
            logger.exception("Failed to persist long-term memory from final answer")
        return {}

    return remember_memory
