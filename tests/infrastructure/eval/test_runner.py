from __future__ import annotations

from dataclasses import dataclass

from langchain_core.documents import Document

from backend.application.research_chat.dto import ResearchChatRequest
from backend.domain.chat import ChatPlan, ResearchAnswer, TaskType
from backend.workflows.research.contracts import RetrievedContext


@dataclass
class FakeRuntime:
    project_root: object
    retrieval_mode: str = "hybrid"
    chat_primary_provider: str = "none"
    chat_primary_model: str = ""
    openai_api_key: str = ""
    openai_base_url: str = ""


class FakeWorkflow:
    def __init__(self) -> None:
        self.requests: list[ResearchChatRequest] = []

    def invoke_state(self, request: ResearchChatRequest):
        self.requests.append(request)
        return {
            "final_answer": ResearchAnswer(
                task_type=TaskType.FACT_QA,
                plan=ChatPlan(sub_tasks=["检索"], retrieval_focus=["text"], expected_output_format="answer"),
                result={"answer": "NaFePO4 has 154 mAh/g"},
                citations=[],
                traces=[],
            ),
            "retrieved_context": RetrievedContext(
                documents=[
                    Document(page_content="NaFePO4 reversible capacity reaches 154 mAh/g.", metadata={})
                ],
                citations=[],
            ),
        }


def test_run_ragas_benchmark_builds_legacy_compatible_summary(tmp_path) -> None:
    from backend.infrastructure.eval.runner import run_ragas_benchmark

    workflow = FakeWorkflow()
    runtime = FakeRuntime(project_root=tmp_path)
    records = [
        {
            "question": "NaFePO4 的容量是多少？",
            "ground_truth": "154 mAh/g",
        }
    ]

    summary = run_ragas_benchmark(records=records, workflow=workflow, runtime=runtime, mode="hybrid", use_llm=False)

    assert summary.total_questions == 1
    assert summary.mode == "hybrid"
    assert summary.llm_used is False
    assert summary.rows[0]["question"] == "NaFePO4 的容量是多少？"
    assert summary.rows[0]["answer"] == "NaFePO4 has 154 mAh/g"
    assert summary.rows[0]["ground_truth"] == "154 mAh/g"
    assert set(summary.rows[0]) == {
        "question",
        "answer",
        "ground_truth",
        "faithfulness",
        "answer_relevancy",
        "context_precision",
        "context_recall",
        "elapsed_s",
    }
    assert workflow.requests[0].query == "NaFePO4 的容量是多少？"


def test_run_ragas_benchmark_falls_back_when_llm_scoring_cannot_run(
    monkeypatch,
    tmp_path,
) -> None:
    from backend.infrastructure.eval import runner

    workflow = FakeWorkflow()
    runtime = FakeRuntime(
        project_root=tmp_path,
        chat_primary_provider="openai",
        chat_primary_model="gpt-4o-mini",
        openai_api_key="test-key",
    )
    records = [
        {
            "question": "NaFePO4 的容量是多少？",
            "ground_truth": "154 mAh/g",
        }
    ]

    import builtins

    original_import = builtins.__import__

    def blocked_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name in {"datasets", "ragas", "langchain_openai"}:
            raise ImportError(f"blocked optional dependency: {name}")
        return original_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", blocked_import)

    summary = runner.run_ragas_benchmark(
        records=records,
        workflow=workflow,
        runtime=runtime,
        mode="hybrid",
        use_llm=True,
    )

    assert summary.llm_used is False
    assert summary.faithfulness > 0.0


def test_run_ragas_benchmark_uses_unique_session_prefix_per_eval_run(tmp_path) -> None:
    from backend.infrastructure.eval.runner import run_ragas_benchmark

    workflow = FakeWorkflow()
    runtime = FakeRuntime(project_root=tmp_path)
    records = [
        {"question": "q1", "ground_truth": "a1"},
        {"question": "q2", "ground_truth": "a2"},
    ]

    run_ragas_benchmark(
        records=records,
        workflow=workflow,
        runtime=runtime,
        mode="hybrid",
        use_llm=False,
    )
    first_run_session_ids = [request.session_id for request in workflow.requests]

    run_ragas_benchmark(
        records=records,
        workflow=workflow,
        runtime=runtime,
        mode="hybrid",
        use_llm=False,
    )
    second_run_session_ids = [request.session_id for request in workflow.requests[2:]]

    assert len(first_run_session_ids) == 2
    assert len(second_run_session_ids) == 2
    assert first_run_session_ids[0] != first_run_session_ids[1]
    assert second_run_session_ids[0] != second_run_session_ids[1]
    assert set(first_run_session_ids).isdisjoint(second_run_session_ids)
    assert all(session_id.startswith("eval::") for session_id in first_run_session_ids)
    assert all(session_id.startswith("eval::") for session_id in second_run_session_ids)
