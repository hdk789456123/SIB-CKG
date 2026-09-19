from __future__ import annotations

from backend.application.research_chat.dto import ResearchChatRequest
from backend.application.research_chat.events import PlanPayload
from backend.application.research_chat.service import ResearchChatService
from backend.domain.chat import ChatPlan, ResearchAnswer, TaskType


class DummyWorkflow:
    def __init__(self) -> None:
        self.invoke_requests: list[ResearchChatRequest] = []

    def invoke(self, request: ResearchChatRequest) -> ResearchAnswer:
        self.invoke_requests.append(request)
        return ResearchAnswer(
            task_type=TaskType.FACT_QA,
            plan=ChatPlan(
                sub_tasks=["检索"],
                retrieval_focus=["text"],
                expected_output_format="answer",
            ),
            result={"answer": f"echo:{request.query}"},
            citations=[],
            traces=[],
        )

    def stream(self, request: ResearchChatRequest):
        yield (
            "custom",
            {
                "event": "plan",
                "data": {
                    "task_type": "fact_qa",
                    "sub_tasks": ["检索"],
                    "retrieval_focus": ["text"],
                    "expected_output_format": "answer",
                    "entities": [],
                },
            },
        )
        yield ("custom", {"event": "token", "text": "echo:"})
        yield ("values", {"final_answer": self.invoke(request)})

    def answer_from_state(self, state):
        return state["final_answer"]


def test_service_run_returns_domain_answer() -> None:
    service = ResearchChatService(DummyWorkflow())  # type: ignore[arg-type]

    result = service.run(ResearchChatRequest(query="test"))

    assert result.answer.result["answer"] == "echo:test"


def test_service_run_still_returns_answer_when_memory_is_enabled() -> None:
    workflow = DummyWorkflow()
    service = ResearchChatService(workflow)  # type: ignore[arg-type]

    result = service.run(
        ResearchChatRequest(query="hello", session_id="thread-1", user_id="alice")
    )

    assert result.answer.result["answer"] == "echo:hello"
    assert len(workflow.invoke_requests) == 1
    forwarded = workflow.invoke_requests[0]
    assert forwarded.session_id == "thread-1"
    assert forwarded.user_id == "alice"


def test_service_stream_emits_done_event() -> None:
    service = ResearchChatService(DummyWorkflow())  # type: ignore[arg-type]

    events = list(service.stream(ResearchChatRequest(query="test")))

    assert [event.event for event in events] == ["plan", "token", "done"]


class NoFinalStateWorkflow(DummyWorkflow):
    def stream(self, request: ResearchChatRequest):
        yield (
            "custom",
            {
                "event": "plan",
                "data": {
                    "task_type": "fact_qa",
                    "sub_tasks": ["检索"],
                    "retrieval_focus": ["text"],
                    "expected_output_format": "answer",
                    "entities": [],
                },
            },
        )


def test_service_stream_returns_error_when_final_state_missing() -> None:
    service = ResearchChatService(NoFinalStateWorkflow())  # type: ignore[arg-type]

    events = list(service.stream(ResearchChatRequest(query="test")))

    assert [event.event for event in events] == ["plan", "error"]


def test_service_stream_coerces_plan_payload_to_typed_event() -> None:
    service = ResearchChatService(DummyWorkflow())  # type: ignore[arg-type]

    events = list(service.stream(ResearchChatRequest(query="test")))

    assert events[0].event == "plan"
    assert events[0].data == PlanPayload(
        task_type="fact_qa",
        sub_tasks=["检索"],
        retrieval_focus=["text"],
        expected_output_format="answer",
        entities=[],
    )


class InvalidPlanWorkflow(DummyWorkflow):
    def stream(self, request: ResearchChatRequest):
        yield ("custom", {"event": "plan", "data": {"task_type": "fact_qa"}})


def test_service_stream_returns_error_when_plan_payload_shape_is_invalid() -> None:
    service = ResearchChatService(InvalidPlanWorkflow())  # type: ignore[arg-type]

    events = list(service.stream(ResearchChatRequest(query="test")))

    assert [event.event for event in events] == ["error"]
    assert events[0].message == "请求处理失败，请稍后重试。"


def test_service_stream_can_expose_error_details_when_explicitly_enabled() -> None:
    service = ResearchChatService(InvalidPlanWorkflow(), expose_error_details=True)  # type: ignore[arg-type]

    events = list(service.stream(ResearchChatRequest(query="test")))

    assert [event.event for event in events] == ["error"]
    assert "sub_tasks" in events[0].message


class InvalidTaskTypeWorkflow(DummyWorkflow):
    def stream(self, request: ResearchChatRequest):
        yield (
            "custom",
            {
                "event": "plan",
                "data": {
                    "task_type": "invalid_task_type",
                    "sub_tasks": ["检索"],
                    "retrieval_focus": ["text"],
                    "expected_output_format": "answer",
                    "entities": [],
                },
            },
        )


def test_service_stream_returns_error_when_plan_task_type_is_invalid() -> None:
    service = ResearchChatService(InvalidTaskTypeWorkflow())  # type: ignore[arg-type]

    events = list(service.stream(ResearchChatRequest(query="test")))

    assert [event.event for event in events] == ["error"]
    assert events[0].message == "请求处理失败，请稍后重试。"


class NoneTokenWorkflow(DummyWorkflow):
    def stream(self, request: ResearchChatRequest):
        yield (
            "custom",
            {
                "event": "plan",
                "data": {
                    "task_type": "fact_qa",
                    "sub_tasks": ["检索"],
                    "retrieval_focus": ["text"],
                    "expected_output_format": "answer",
                    "entities": [],
                },
            },
        )
        yield ("custom", {"event": "token", "text": None})
        yield ("values", {"final_answer": self.invoke(request)})


def test_service_stream_coerces_none_token_text_to_empty_string() -> None:
    service = ResearchChatService(NoneTokenWorkflow())  # type: ignore[arg-type]

    events = list(service.stream(ResearchChatRequest(query="test")))

    assert [event.event for event in events] == ["plan", "token", "done"]
    assert events[1].text == ""
