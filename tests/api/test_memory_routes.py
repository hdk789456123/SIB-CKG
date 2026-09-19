from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.deps import get_memory_service
from backend.config.settings import AppSettings
from backend.domain.memory import MemorySessionStatus


class DummyMemoryService:
    def __init__(self) -> None:
        self.list_calls: list[dict[str, object]] = []
        self.save_calls: list[dict[str, object]] = []
        self.delete_calls: list[dict[str, object]] = []
        self.clear_calls: list[dict[str, object]] = []
        self.status_calls = 0

    def list_memories(self, *, user_id: str, limit: int):
        self.list_calls.append({"user_id": user_id, "limit": limit})
        return {
            "user_id": user_id,
            "total": 1,
            "memories": [
                {
                    "id": 7,
                    "memory_type": "fact",
                    "content": "Na cathodes prefer dry storage.",
                    "source_query": "storage",
                    "importance": 0.8,
                    "created_at": "2026-04-22T10:00:00",
                }
            ],
        }

    def save_memory(self, **kwargs):
        self.save_calls.append(dict(kwargs))
        return {"ok": True, "message": "记忆已保存"}

    def delete_memory(self, *, memory_id: int, user_id: str):
        self.delete_calls.append({"memory_id": memory_id, "user_id": user_id})
        return {"ok": True, "deleted_id": memory_id}

    def clear_memories(self, *, user_id: str):
        self.clear_calls.append({"user_id": user_id})
        return {"ok": True, "deleted_count": 2}

    def session_status(self):
        self.status_calls += 1
        return MemorySessionStatus(enabled=True, checkpointer=True, message="Checkpointer 就绪")


class DisabledMemoryService(DummyMemoryService):
    def list_memories(self, *, user_id: str, limit: int):
        raise RuntimeError("持久化记忆功能未启用（MEMORY_ENABLED=false）")

    def save_memory(self, **kwargs):
        raise RuntimeError("持久化记忆功能未启用（MEMORY_ENABLED=false）")

    def delete_memory(self, *, memory_id: int, user_id: str):
        raise RuntimeError("持久化记忆功能未启用（MEMORY_ENABLED=false）")

    def clear_memories(self, *, user_id: str):
        raise RuntimeError("持久化记忆功能未启用（MEMORY_ENABLED=false）")

    def session_status(self):
        return MemorySessionStatus(
            enabled=False,
            checkpointer=False,
            message="MEMORY_ENABLED=false",
        )


def test_memory_routes_match_frontend_contract() -> None:
    app = create_app()
    service = DummyMemoryService()
    app.dependency_overrides[get_memory_service] = lambda: service
    client = TestClient(app)

    list_resp = client.get("/memory", params={"user_id": "alice", "limit": 20})
    save_resp = client.post(
        "/memory",
        json={
            "user_id": "alice",
            "content": "Store this",
            "source_query": "query",
            "memory_type": "fact",
            "importance": 0.6,
        },
    )
    delete_resp = client.delete("/memory/7", params={"user_id": "alice"})
    clear_resp = client.delete("/memory", params={"user_id": "alice"})
    status_resp = client.get("/memory/session/status")

    assert list_resp.status_code == 200
    assert list_resp.json() == {
        "user_id": "alice",
        "total": 1,
        "memories": [
            {
                "id": 7,
                "memory_type": "fact",
                "content": "Na cathodes prefer dry storage.",
                "source_query": "storage",
                "importance": 0.8,
                "created_at": "2026-04-22T10:00:00",
            }
        ],
    }
    assert save_resp.status_code == 200
    assert save_resp.json() == {"ok": True, "message": "记忆已保存"}
    assert delete_resp.status_code == 200
    assert delete_resp.json() == {"ok": True, "deleted_id": 7}
    assert clear_resp.status_code == 200
    assert clear_resp.json() == {"ok": True, "deleted_count": 2}
    assert status_resp.status_code == 200
    assert status_resp.json() == {
        "enabled": True,
        "checkpointer": True,
        "message": "Checkpointer 就绪",
    }
    assert service.list_calls == [{"user_id": "alice", "limit": 20}]
    assert service.save_calls == [
        {
            "user_id": "alice",
            "content": "Store this",
            "source_query": "query",
            "memory_type": "fact",
            "importance": 0.6,
        }
    ]
    assert service.delete_calls == [{"memory_id": 7, "user_id": "alice"}]
    assert service.clear_calls == [{"user_id": "alice"}]
    assert service.status_calls == 1


def test_memory_routes_return_503_when_memory_disabled_for_list() -> None:
    app = create_app()
    app.dependency_overrides[get_memory_service] = lambda: DisabledMemoryService()
    client = TestClient(app)

    response = client.get("/memory", params={"user_id": "alice", "limit": 20})

    assert response.status_code == 503
    assert response.json() == {"detail": "请求处理失败，请稍后重试。"}


def test_memory_routes_return_503_when_memory_disabled_for_save() -> None:
    app = create_app()
    app.dependency_overrides[get_memory_service] = lambda: DisabledMemoryService()
    client = TestClient(app)

    response = client.post(
        "/memory",
        json={
            "user_id": "alice",
            "content": "Store this",
            "source_query": "query",
            "memory_type": "fact",
            "importance": 0.6,
        },
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "请求处理失败，请稍后重试。"}


def test_memory_routes_return_503_when_memory_disabled_for_delete_by_id() -> None:
    app = create_app()
    app.dependency_overrides[get_memory_service] = lambda: DisabledMemoryService()
    client = TestClient(app)

    response = client.delete("/memory/7", params={"user_id": "alice"})

    assert response.status_code == 503
    assert response.json() == {"detail": "请求处理失败，请稍后重试。"}


def test_memory_routes_return_503_when_memory_disabled_for_clear() -> None:
    app = create_app()
    app.dependency_overrides[get_memory_service] = lambda: DisabledMemoryService()
    client = TestClient(app)

    response = client.delete("/memory", params={"user_id": "alice"})

    assert response.status_code == 503
    assert response.json() == {"detail": "请求处理失败，请稍后重试。"}


def test_memory_routes_status_when_memory_disabled() -> None:
    app = create_app()
    app.dependency_overrides[get_memory_service] = lambda: DisabledMemoryService()
    client = TestClient(app)

    response = client.get("/memory/session/status")

    assert response.status_code == 200
    assert response.json() == {
        "enabled": False,
        "checkpointer": False,
        "message": "MEMORY_ENABLED=false",
    }


def test_memory_routes_can_expose_runtime_error_details_when_enabled() -> None:
    app = create_app(AppSettings(_env_file=None, expose_error_details=True))
    app.dependency_overrides[get_memory_service] = lambda: DisabledMemoryService()
    client = TestClient(app)

    response = client.get("/memory", params={"user_id": "alice", "limit": 20})

    assert response.status_code == 503
    assert "MEMORY_ENABLED=false" in response.json()["detail"]
