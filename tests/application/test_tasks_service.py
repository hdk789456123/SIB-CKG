from __future__ import annotations

from types import SimpleNamespace

from backend.api.schemas.chat import ChatResponse
from backend.application.research_chat.dto import ResearchChatRequest
from backend.application.tasks.service import TasksService
from backend.domain.chat import ChatPlan, ResearchAnswer, TaskType


class FakeResearchChatService:
    def __init__(self) -> None:
        self.calls: list[ResearchChatRequest] = []

    def run(self, request: ResearchChatRequest):
        self.calls.append(request)
        return SimpleNamespace(
            answer={
                "task_type": TaskType.FACT_QA,
                "plan": {},
                "result": {"answer": f"reply:{request.query}"},
                "citations": (),
                "trust_report": None,
                "traces": (),
                "graph_rag": None,
                "crag": None,
                "self_rag": None,
                "llm_judge": None,
            }
        )


class FakeResearchChatServiceReturningResearchAnswer(FakeResearchChatService):
    def run(self, request: ResearchChatRequest):
        self.calls.append(request)
        return SimpleNamespace(
            answer=ResearchAnswer(
                task_type=TaskType.FACT_QA,
                plan=ChatPlan(sub_tasks=["检索"], retrieval_focus=["text"], expected_output_format="answer"),
                result={"answer": f"reply:{request.query}"},
                citations=[],
                traces=[],
            )
        )


class FakeResearchChatServiceReturningInvalidAnswer(FakeResearchChatService):
    def run(self, request: ResearchChatRequest):
        self.calls.append(request)
        return SimpleNamespace(answer=42)


def test_tasks_service_forwards_query_session_user_and_history() -> None:
    chat_service = FakeResearchChatService()
    service = TasksService(chat_service=chat_service)

    result = service.run(
        query="hello",
        mode="hybrid",
        history=[{"role": "assistant", "content": "context"}],
        session_id="thread-7",
        user_id="user-9",
    )

    assert chat_service.calls[0].query == "hello"
    assert chat_service.calls[0].session_id == "thread-7"
    assert chat_service.calls[0].user_id == "user-9"
    assert result["result"]["answer"] == "reply:hello"


def test_tasks_service_accepts_research_answer_result() -> None:
    chat_service = FakeResearchChatServiceReturningResearchAnswer()
    service = TasksService(chat_service=chat_service)

    result = service.run(
        query="hello",
        mode="hybrid",
        history=[],
        session_id="thread-7",
        user_id="user-9",
    )

    assert result["task_type"] == "fact_qa"
    assert result["result"]["answer"] == "reply:hello"


def test_tasks_service_normalizes_dict_answer_through_chat_response() -> None:
    chat_service = FakeResearchChatService()
    service = TasksService(chat_service=chat_service)

    result = service.run(
        query="hello",
        mode="hybrid",
        history=[],
        session_id="thread-7",
        user_id="user-9",
    )

    expected = ChatResponse.model_validate(
        {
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
    ).model_dump(mode="json")

    assert result == expected


def test_tasks_service_raises_clear_error_for_unsupported_answer_type() -> None:
    chat_service = FakeResearchChatServiceReturningInvalidAnswer()
    service = TasksService(chat_service=chat_service)

    try:
        service.run(
            query="hello",
            mode="hybrid",
            history=[],
            session_id="thread-7",
            user_id="user-9",
        )
    except TypeError as exc:
        assert str(exc) == "Unsupported research chat answer type for tasks compatibility: int"
    else:
        raise AssertionError("Expected TypeError for unsupported answer type")
