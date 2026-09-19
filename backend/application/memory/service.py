from __future__ import annotations

from typing import Protocol

from backend.domain.memory import MemoryItem, MemoryList, MemoryRecord, MemorySessionStatus


class MemoryRepository(Protocol):
    def list_for_user(self, user_id: str, limit: int) -> list[MemoryRecord]: ...

    def save(self, record: MemoryRecord) -> None: ...

    def delete(self, memory_id: int, user_id: str) -> bool: ...

    def clear(self, user_id: str) -> int: ...


class MemoryRuntime(Protocol):
    def is_enabled(self) -> bool: ...

    def session_status(self) -> MemorySessionStatus: ...


class MemoryService:
    def __init__(self, repository: MemoryRepository, runtime: MemoryRuntime) -> None:
        self._repository = repository
        self._runtime = runtime

    def _ensure_enabled(self) -> None:
        if not self._runtime.is_enabled():
            raise RuntimeError("持久化记忆功能未启用（MEMORY_ENABLED=false）")

    def list_memories(self, *, user_id: str, limit: int) -> MemoryList:
        self._ensure_enabled()
        records = self._repository.list_for_user(user_id, limit)
        memories = [
            MemoryItem(
                id=record.id,
                memory_type=record.memory_type,
                content=record.content,
                source_query=record.source_query,
                importance=record.importance,
                created_at=record.created_at,
            )
            for record in records
        ]
        return MemoryList(user_id=user_id, total=len(memories), memories=memories)

    def save_memory(
        self,
        *,
        user_id: str,
        content: str,
        source_query: str,
        memory_type: str,
        importance: float,
    ) -> dict[str, object]:
        self._ensure_enabled()
        self._repository.save(
            MemoryRecord(
                user_id=user_id,
                memory_type=memory_type,
                content=content,
                source_query=source_query,
                importance=importance,
            )
        )
        return {"ok": True, "message": "记忆已保存"}

    def delete_memory(self, *, memory_id: int, user_id: str) -> dict[str, object]:
        self._ensure_enabled()
        deleted = self._repository.delete(memory_id, user_id)
        if not deleted:
            raise KeyError("记忆条目不存在或无权限删除")
        return {"ok": True, "deleted_id": memory_id}

    def clear_memories(self, *, user_id: str) -> dict[str, object]:
        self._ensure_enabled()
        deleted_count = self._repository.clear(user_id)
        return {"ok": True, "deleted_count": deleted_count}

    def session_status(self) -> MemorySessionStatus:
        return self._runtime.session_status()
