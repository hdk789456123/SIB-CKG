from __future__ import annotations

import logging
from typing import Any, Protocol

from backend.config.settings import AppSettings
from backend.domain.chat import ResearchAnswer
from backend.domain.memory import MemoryRecord, MemorySessionStatus
from backend.domain.trust import TrustReport
from backend.workflows.research.contracts import LoadedMemoryContext

logger = logging.getLogger(__name__)

_MEMORY_PROMPT_LIMIT = 10
_MEMORY_MAX_CONTENT_LEN = 400
_MEMORY_MIN_ANSWER_LEN = 80
_MEMORY_MIN_CONFIDENCE = 0.5
_MEMORY_SKIP_PREFIXES = ("[证据不足]", "[注意]", "[Verifier]")


class _MemoryRepository(Protocol):
    def list_for_user(self, user_id: str, limit: int) -> list[MemoryRecord]: ...

    def save(self, record: MemoryRecord) -> None: ...


class PersistentMemoryRuntime:
    def __init__(
        self,
        settings: AppSettings,
        checkpointer_factory: Any,
        repository: _MemoryRepository | None = None,
    ) -> None:
        self._settings = settings
        self._checkpointer_factory = checkpointer_factory
        self._repository = repository

    def is_enabled(self) -> bool:
        return bool(self._settings.memory_enabled)

    def session_status(self) -> MemorySessionStatus:
        if not self.is_enabled():
            return MemorySessionStatus(
                enabled=False,
                checkpointer=False,
                message="MEMORY_ENABLED=false",
            )

        try:
            checkpointer = self._checkpointer_factory.build()
        except Exception:
            logger.exception("Failed to initialize LangGraph checkpointer")
            return MemorySessionStatus(
                enabled=True,
                checkpointer=False,
                message="Checkpointer 初始化失败，已退回无状态模式",
            )

        return MemorySessionStatus(
            enabled=True,
            checkpointer=checkpointer is not None,
            message="Checkpointer 就绪"
            if checkpointer is not None
            else "Checkpointer 初始化失败，退回无状态模式",
        )

    def load_for_prompt(self, *, user_id: str) -> LoadedMemoryContext:
        normalized_user_id = (user_id or "").strip()
        if not self.is_enabled() or not normalized_user_id or self._repository is None:
            return LoadedMemoryContext()

        try:
            memories = self._repository.list_for_user(normalized_user_id, limit=_MEMORY_PROMPT_LIMIT)
        except Exception:
            logger.exception("Failed to load long-term memories for prompt context")
            return LoadedMemoryContext()

        if not memories:
            return LoadedMemoryContext()

        prompt_lines = ["【用户长期记忆（历史关键结论，仅供参考，不能替代当前证据）】"]
        dumped_memories: list[dict[str, object]] = []
        for index, memory in enumerate(memories, start=1):
            prompt_lines.append(f"{index}. [{memory.memory_type}] {memory.content}")
            dumped_memories.append(memory.model_dump(mode="json"))

        return LoadedMemoryContext(
            memories=dumped_memories,
            prompt_text="\n".join(prompt_lines),
        )

    def remember_answer(
        self,
        *,
        user_id: str,
        query: str,
        answer: ResearchAnswer,
        trust_report: TrustReport | None,
    ) -> None:
        normalized_user_id = (user_id or "").strip()
        normalized_query = (query or "").strip()
        if not self.is_enabled() or not normalized_user_id or self._repository is None:
            return

        answer_text = self._extract_answer_text(answer)
        if not answer_text or len(answer_text) < _MEMORY_MIN_ANSWER_LEN:
            return
        if any(answer_text.startswith(prefix) for prefix in _MEMORY_SKIP_PREFIXES):
            return

        report = trust_report
        if report is None:
            return
        if not report.answer_supported:
            return
        if (report.confidence or 0.0) < _MEMORY_MIN_CONFIDENCE:
            return
        importance = min(max(report.confidence or 0.0, 0.0), 1.0)

        try:
            self._repository.save(
                MemoryRecord(
                    user_id=normalized_user_id,
                    memory_type="fact",
                    content=answer_text[:_MEMORY_MAX_CONTENT_LEN],
                    source_query=normalized_query,
                    importance=importance,
                )
            )
        except Exception:
            logger.exception("Failed to persist long-term memory from supported answer")

    def _extract_answer_text(self, answer: ResearchAnswer) -> str:
        for key in ("answer", "summary", "comparison"):
            value = answer.result.get(key)
            if isinstance(value, str):
                text = value.strip()
                if text:
                    return text
        return ""
