from __future__ import annotations

import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.deps import get_research_chat_service
from backend.application.research_chat.dto import ResearchChatRequest
from backend.application.research_chat.events import DoneEvent, PlanEvent, TokenEvent
from backend.domain.chat import ChatPlan, ChatTrace, ResearchAnswer, TaskType


class DummyService:
    def __init__(self) -> None:
        self.run_requests: list[ResearchChatRequest] = []
        self.stream_requests: list[ResearchChatRequest] = []

    def _answer_for(self, request: ResearchChatRequest) -> ResearchAnswer:
        return ResearchAnswer(
            task_type=TaskType.FACT_QA,
            plan=ChatPlan(
                sub_tasks=["检索证据"],
                retrieval_focus=["text"],
                expected_output_format="answer",
                entities=[],
            ),
            result={"answer": f"reply:{request.query}"},
            citations=[],
            traces=[],
            graph_rag={
                "entities": ["layered oxide"],
                "community_summaries": ["社区 #2: layered oxide 材料容量更高"],
                "graph_context": "知识图谱检索结果：layered oxide --[has_property]--> 160 mAh g-1",
            },
            crag={"decision": "correct", "refined_docs_count": 1},
            self_rag=[
                {
                    "claim": "Layered oxides are common.",
                    "is_supported": True,
                    "reasoning": "Found in sources.",
                    "action": "keep",
                }
            ],
            llm_judge=[
                {
                    "claim": "Layered oxides are common.",
                    "verdict": "supported",
                    "evidence_ids": [1],
                    "reasoning": "Cited evidence supports the claim.",
                }
            ],
        )

    def run(self, request: ResearchChatRequest):
        self.run_requests.append(request)
        return SimpleNamespace(answer=self._answer_for(request))

    def stream(self, request: ResearchChatRequest):
        self.stream_requests.append(request)
        yield PlanEvent(
            data={
                "task_type": "fact_qa",
                "sub_tasks": ["检索证据"],
                "retrieval_focus": ["text"],
                "expected_output_format": "answer",
                "entities": [],
            }
        )
        yield TokenEvent(text="reply:")
        yield DoneEvent(response=self._answer_for(request))


class TracefulDummyService(DummyService):
    def _answer_for(self, request: ResearchChatRequest) -> ResearchAnswer:
        answer = super()._answer_for(request)
        answer.traces = [
            ChatTrace(name="planner", detail="task_type=fact_qa, focus=text", status="completed"),
            ChatTrace(
                name="retrieve",
                detail=f"mode={request.mode or 'default'}, documents=0",
                status="completed",
            ),
        ]
        return answer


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


def test_chat_route_returns_frontend_shape() -> None:
    service = DummyService()
    app = create_app()
    app.dependency_overrides[get_research_chat_service] = lambda: service
    client = TestClient(app)

    response = client.post("/chat", json={"query": "hello"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["task_type"] == "fact_qa"
    assert payload["result"]["answer"] == "reply:hello"
    assert payload["graph_rag"]["entities"] == ["layered oxide"]
    assert payload["graph_rag"]["community_summaries"] == ["社区 #2: layered oxide 材料容量更高"]
    assert "160 mAh g-1" in payload["graph_rag"]["graph_context"]
    # Phase 5 sidecars must be exposed to the frontend when present.
    assert payload["crag"] == {"decision": "correct", "refined_docs_count": 1}
    assert payload["self_rag"] == [
        {
            "claim": "Layered oxides are common.",
            "is_supported": True,
            "reasoning": "Found in sources.",
            "action": "keep",
        }
    ]
    assert payload["llm_judge"] == [
        {
            "claim": "Layered oxides are common.",
            "verdict": "supported",
            "evidence_ids": [1],
            "reasoning": "Cited evidence supports the claim.",
        }
    ]


def test_chat_route_preserves_history_and_session_context() -> None:
    service = DummyService()
    app = create_app()
    app.dependency_overrides[get_research_chat_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/chat",
        json={
            "query": "hello",
            "session_id": "thread-7",
            "user_id": "user-9",
            "history": [
                {"role": "assistant", "content": "earlier answer"},
                {"role": "user", "content": "follow-up"},
            ],
        },
    )

    assert response.status_code == 200
    assert len(service.run_requests) == 1
    forwarded = service.run_requests[0]
    assert forwarded.session_id == "thread-7"
    assert forwarded.user_id == "user-9"
    assert [message.role for message in forwarded.history] == ["assistant", "user"]
    assert [message.content for message in forwarded.history] == [
        "earlier answer",
        "follow-up",
    ]


def test_stream_route_returns_sse_frames() -> None:
    service = DummyService()
    app = create_app()
    app.dependency_overrides[get_research_chat_service] = lambda: service
    client = TestClient(app)

    response = client.post(
        "/chat/stream",
        json={
            "query": "hello",
            "session_id": "thread-99",
            "history": [{"role": "assistant", "content": "cached context"}],
        },
    )

    assert response.status_code == 200
    events = _parse_sse_events(response.text)

    assert [event_name for event_name, _ in events] == ["plan", "token", "done"]

    done_payload = dict(events[-1][1])
    assert done_payload["result"] == {"answer": "reply:hello"}
    assert done_payload["graph_rag"] == {
        "entities": ["layered oxide"],
        "community_summaries": ["社区 #2: layered oxide 材料容量更高"],
        "graph_context": "知识图谱检索结果：layered oxide --[has_property]--> 160 mAh g-1",
    }
    assert done_payload["crag"] == {"decision": "correct", "refined_docs_count": 1}
    assert done_payload["self_rag"] == [
        {
            "claim": "Layered oxides are common.",
            "is_supported": True,
            "reasoning": "Found in sources.",
            "action": "keep",
        }
    ]
    assert done_payload["llm_judge"] == [
        {
            "claim": "Layered oxides are common.",
            "verdict": "supported",
            "evidence_ids": [1],
            "reasoning": "Cited evidence supports the claim.",
        }
    ]
    assert len(service.stream_requests) == 1
    forwarded = service.stream_requests[0]
    assert forwarded.session_id == "thread-99"
    assert [message.content for message in forwarded.history] == ["cached context"]


def test_stream_route_plan_frame_keeps_legacy_frontend_shape() -> None:
    service = DummyService()
    app = create_app()
    app.dependency_overrides[get_research_chat_service] = lambda: service
    client = TestClient(app)

    response = client.post("/chat/stream", json={"query": "hello"})

    assert response.status_code == 200
    events = _parse_sse_events(response.text)
    assert events[0] == (
        "plan",
        {
            "task_type": "fact_qa",
            "sub_tasks": ["检索证据"],
            "retrieval_focus": ["text"],
            "expected_output_format": "answer",
            "entities": [],
        },
    )


def test_stream_route_done_frame_preserves_trace_payloads() -> None:
    service = TracefulDummyService()
    app = create_app()
    app.dependency_overrides[get_research_chat_service] = lambda: service
    client = TestClient(app)

    response = client.post("/chat/stream", json={"query": "hello", "mode": "dense"})

    assert response.status_code == 200
    events = _parse_sse_events(response.text)
    assert events[-1][0] == "done"
    assert events[-1][1]["traces"] == [
        {
            "name": "planner",
            "detail": "task_type=fact_qa, focus=text",
            "status": "completed",
        },
        {
            "name": "retrieve",
            "detail": "mode=dense, documents=0",
            "status": "completed",
        },
    ]
