from __future__ import annotations

import pytest

from backend.application.memory.service import MemoryService
from backend.config.settings import AppSettings
from backend.domain.chat import ChatPlan, ResearchAnswer, TaskType
from backend.domain.memory import MemoryRecord, MemorySessionStatus
from backend.domain.trust import TrustReport
from backend.infrastructure.persistence.runtime import PersistentMemoryRuntime


class FakeRepository:
    def __init__(self) -> None:
        self.records = [
            MemoryRecord(
                id=1,
                user_id="alice",
                memory_type="fact",
                content="Layered oxides degrade with moisture.",
                source_query="stability",
                importance=0.9,
                created_at="2026-04-22T10:00:00",
            )
        ]
        self.deleted_ids: list[int] = []
        self.deleted_users: list[str] = []
        self.saved_payloads: list[MemoryRecord] = []

    def list_for_user(self, user_id: str, limit: int) -> list[MemoryRecord]:
        return self.records[:limit]

    def save(self, record: MemoryRecord) -> None:
        self.saved_payloads.append(record)

    def delete(self, memory_id: int, user_id: str) -> bool:
        self.deleted_ids.append(memory_id)
        self.deleted_users.append(user_id)
        return True

    def clear(self, user_id: str) -> int:
        self.deleted_users.append(user_id)
        return 3


class EnabledRuntime:
    def __init__(self) -> None:
        self.status_calls = 0

    def is_enabled(self) -> bool:
        return True

    def session_status(self) -> MemorySessionStatus:
        self.status_calls += 1
        return MemorySessionStatus(enabled=True, checkpointer=True, message="Checkpointer 就绪")


class DisabledRuntime:
    def is_enabled(self) -> bool:
        return False

    def session_status(self) -> MemorySessionStatus:
        raise AssertionError("CRUD guard should not probe session status")


class ExplodingCheckpointerFactory:
    def build(self):
        raise RuntimeError("dsn=mysql://root:secret@db:3306")


def test_memory_service_preserves_frontend_response_shapes() -> None:
    runtime = EnabledRuntime()
    service = MemoryService(FakeRepository(), runtime)

    payload = service.list_memories(user_id="alice", limit=20)

    assert payload.user_id == "alice"
    assert payload.total == 1
    assert payload.memories[0].content.startswith("Layered oxides")
    assert payload.memories[0].id == 1


def test_memory_service_save_delete_and_clear_contracts() -> None:
    repository = FakeRepository()
    runtime = EnabledRuntime()
    service = MemoryService(repository, runtime)

    save_result = service.save_memory(
        user_id="alice",
        content="Store this",
        source_query="query",
        memory_type="fact",
        importance=0.6,
    )
    delete_result = service.delete_memory(memory_id=7, user_id="alice")
    clear_result = service.clear_memories(user_id="alice")

    assert save_result == {"ok": True, "message": "记忆已保存"}
    assert repository.saved_payloads[-1].content == "Store this"
    assert delete_result == {"ok": True, "deleted_id": 7}
    assert clear_result == {"ok": True, "deleted_count": 3}
    assert runtime.status_calls == 0


def test_memory_service_reports_session_status() -> None:
    runtime = EnabledRuntime()
    service = MemoryService(FakeRepository(), runtime)

    status = service.session_status()

    assert status.enabled is True
    assert status.checkpointer is True
    assert runtime.status_calls == 1


def test_memory_service_rejects_list_when_memory_disabled() -> None:
    service = MemoryService(FakeRepository(), DisabledRuntime())

    with pytest.raises(RuntimeError, match="MEMORY_ENABLED"):
        service.list_memories(user_id="alice", limit=20)


def test_memory_service_rejects_delete_when_memory_disabled() -> None:
    service = MemoryService(FakeRepository(), DisabledRuntime())

    with pytest.raises(RuntimeError, match="MEMORY_ENABLED"):
        service.delete_memory(memory_id=1, user_id="alice")


def test_memory_service_rejects_clear_when_memory_disabled() -> None:
    service = MemoryService(FakeRepository(), DisabledRuntime())

    with pytest.raises(RuntimeError, match="MEMORY_ENABLED"):
        service.clear_memories(user_id="alice")


def test_runtime_session_status_masks_internal_checkpointer_error_message() -> None:
    runtime = PersistentMemoryRuntime(
        AppSettings(memory_enabled=True),
        ExplodingCheckpointerFactory(),
    )

    status = runtime.session_status()

    assert status.enabled is True
    assert status.checkpointer is False
    assert status.message == "Checkpointer 初始化失败，已退回无状态模式"
    assert "secret" not in status.message


def test_persistent_memory_runtime_formats_prompt_like_legacy_memory_module() -> None:
    runtime = PersistentMemoryRuntime(
        AppSettings(memory_enabled=True),
        checkpointer_factory=object(),
        repository=FakeRepository(),
    )

    loaded = runtime.load_for_prompt(user_id="alice")

    assert (
        loaded.prompt_text
        == "【用户长期记忆（历史关键结论，仅供参考，不能替代当前证据）】\n1. [fact] Layered oxides degrade with moisture."
    )


def test_persistent_memory_runtime_skips_unsupported_or_short_answers() -> None:
    repository = FakeRepository()
    runtime = PersistentMemoryRuntime(
        AppSettings(memory_enabled=True),
        checkpointer_factory=object(),
        repository=repository,
    )

    runtime.remember_answer(
        user_id="alice",
        query="q",
        answer=ResearchAnswer(
            task_type=TaskType.FACT_QA,
            plan=ChatPlan(),
            result={"answer": "short"},
            citations=[],
            traces=[],
        ),
        trust_report=TrustReport(answer_supported=True, confidence=0.9),
    )

    assert repository.saved_payloads == []
