from __future__ import annotations

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.deps import get_tasks_service


class DummyTasksService:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def run(self, *, query: str, mode: str | None, history, session_id: str, user_id: str):
        self.calls.append(
            {
                "query": query,
                "mode": mode,
                "history": history,
                "session_id": session_id,
                "user_id": user_id,
            }
        )
        return {
            "task_type": "fact_qa",
            "plan": {},
            "result": {"answer": f"reply:{query}"},
            "citations": [],
            "trust_report": None,
            "traces": [],
            "graph_rag": None,
            "crag": None,
            "self_rag": None,
            "llm_judge": None,
        }


def test_tasks_route_matches_old_contract() -> None:
    app = create_app()
    service = DummyTasksService()
    app.dependency_overrides[get_tasks_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/tasks/run",
        json={
            "query": "hello",
            "mode": "hybrid",
            "history": [{"role": "assistant", "content": "context"}],
            "session_id": "thread-7",
            "user_id": "user-9",
        },
    )

    assert response.status_code == 200
    assert response.json()["result"] == {"answer": "reply:hello"}
    assert service.calls == [
        {
            "query": "hello",
            "mode": "hybrid",
            "history": [{"role": "assistant", "content": "context"}],
            "session_id": "thread-7",
            "user_id": "user-9",
        }
    ]


def test_tasks_route_serializes_sidecars_and_traces_like_chat_response() -> None:
    app = create_app()
    service = DummyTasksService()
    app.dependency_overrides[get_tasks_service] = lambda: service
    client = TestClient(app)

    response = client.post("/tasks/run", json={"query": "hello"})

    assert response.status_code == 200
    assert response.json() == {
        "task_type": "fact_qa",
        "plan": {},
        "result": {"answer": "reply:hello"},
        "citations": [],
        "trust_report": None,
        "traces": [],
        "graph_rag": None,
        "crag": None,
        "self_rag": None,
        "llm_judge": None,
    }
