from __future__ import annotations

import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.deps import get_research_chat_service, get_tasks_service
from backend.application.research_chat.dto import ResearchChatRequest
from backend.application.research_chat.events import DoneEvent, PlanEvent
from backend.domain.chat import ChatPlan, ChatTrace, ResearchAnswer, TaskType


def _parse_sse_events(payload: str) -> list[tuple[str, dict[str, object]]]:
    events: list[tuple[str, dict[str, object]]] = []
    for chunk in payload.strip().split("\n\n"):
        lines = [line for line in chunk.splitlines() if line]
        if not lines:
            continue

        event_name = ""
        data: dict[str, object] = {}
        for line in lines:
            if line.startswith("event: "):
                event_name = line.removeprefix("event: ").strip()
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: ").strip())

        events.append((event_name, data))

    return events


class RecordingMainlineService:
    def __init__(self) -> None:
        self.run_calls: list[ResearchChatRequest] = []
        self.stream_calls: list[ResearchChatRequest] = []

    def _answer_for(self, request: ResearchChatRequest) -> ResearchAnswer:
        return ResearchAnswer(
            task_type=TaskType.FACT_QA,
            plan=ChatPlan(
                sub_tasks=["检索"],
                retrieval_focus=["text"],
                expected_output_format="answer",
            ),
            result={"answer": f"reply:{request.query}"},
            citations=[],
            traces=[
                ChatTrace(
                    name="retrieve",
                    detail=f"mode={request.mode or 'default'}",
                    status="completed",
                )
            ],
        )

    def run(self, request: ResearchChatRequest):
        self.run_calls.append(request)
        return SimpleNamespace(answer=self._answer_for(request))

    def stream(self, request: ResearchChatRequest):
        self.stream_calls.append(request)
        yield PlanEvent(
            data={
                "task_type": "fact_qa",
                "sub_tasks": ["检索"],
                "retrieval_focus": ["text"],
                "expected_output_format": "answer",
                "entities": [],
            }
        )
        yield DoneEvent(response=self._answer_for(request))


class RecordingTasksService:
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
            "plan": {
                "sub_tasks": ["检索"],
                "retrieval_focus": ["text"],
                "expected_output_format": "answer",
                "entities": [],
            },
            "result": {"answer": f"reply:{query}"},
            "citations": [],
            "trust_report": None,
            "traces": [
                {
                    "name": "retrieve",
                    "detail": f"mode={mode or 'default'}",
                    "status": "completed",
                }
            ],
            "graph_rag": None,
            "crag": None,
            "self_rag": None,
            "llm_judge": None,
        }


def test_chat_and_tasks_contracts_match_for_same_query_and_mode() -> None:
    app = create_app()
    chat_service = RecordingMainlineService()
    tasks_service = RecordingTasksService()
    app.dependency_overrides[get_research_chat_service] = lambda: chat_service
    app.dependency_overrides[get_tasks_service] = lambda: tasks_service
    client = TestClient(app)

    chat = client.post("/chat", json={"query": "hello", "mode": "dense"})
    tasks = client.post("/tasks/run", json={"query": "hello", "mode": "dense"})

    assert chat.status_code == 200
    assert tasks.status_code == 200
    assert chat.json() == tasks.json()


def test_chat_stream_done_frame_matches_chat_contract_for_same_query_and_mode() -> None:
    app = create_app()
    chat_service = RecordingMainlineService()
    app.dependency_overrides[get_research_chat_service] = lambda: chat_service
    client = TestClient(app)

    chat = client.post("/chat", json={"query": "hello", "mode": "dense"})
    stream = client.post("/chat/stream", json={"query": "hello", "mode": "dense"})

    assert chat.status_code == 200
    assert stream.status_code == 200
    events = _parse_sse_events(stream.text)
    assert [event_name for event_name, _ in events] == ["plan", "done"]
    assert events[-1] == ("done", chat.json())
