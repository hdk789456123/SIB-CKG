from __future__ import annotations

from typing import Any

from langchain_core.documents import Document

import backend.config.containers as containers_module
import backend.workflows.research.nodes.answer as answer_node_module
from backend.application.research_chat.dto import ResearchChatRequest
from backend.config.containers import Container
from backend.config.settings import AppSettings
from backend.domain.chat import ChatPlan, ResearchAnswer, TaskType
from backend.domain.citation import Citation
from backend.domain.trust import TrustReport
from backend.infrastructure.research.planning import PlanSchema
from backend.workflows.research.contracts import (
    AnswerDraft,
    CRAGContext,
    GraphRAGContext,
    LoadedMemoryContext,
    RetrievedContext,
    SelfRAGReflection,
    VerificationOutcome,
    plan_payload_from_draft,
)
from backend.workflows.research.graph import ResearchWorkflow
from backend.workflows.research.nodes.answer import make_answer_node
from backend.workflows.research.nodes.evidence_gate import make_evidence_gate_node
from backend.workflows.research.nodes.finalize import make_finalize_node
from backend.workflows.research.nodes.mcp import make_mcp_node
from backend.workflows.research.nodes.memory import (
    make_load_memory_node,
    make_remember_memory_node,
)
from backend.workflows.research.nodes.retrieve import make_retrieve_node
from backend.workflows.research.nodes.verify import make_verify_node
from backend.workflows.research.policies.evidence import EvidencePolicySettings, NoEvidencePolicy
from backend.workflows.research.policies.routing import should_run_mcp


class RecordingCompiledGraph:
    def __init__(self) -> None:
        self.last_state: dict[str, Any] | None = None
        self.last_config: dict[str, Any] | None = None

    def invoke(self, state: dict[str, Any], config: dict[str, Any] | None = None):
        self.last_state = state
        self.last_config = config
        return {
            "final_answer": ResearchAnswer(
                task_type=TaskType.FACT_QA,
                plan=ChatPlan(
                    sub_tasks=["检索"],
                    retrieval_focus=["text"],
                    expected_output_format="answer",
                ),
                result={"answer": "hello"},
                citations=[],
                traces=[],
            )
        }


class _PlanDraft:
    task_type = TaskType.FACT_QA
    sub_tasks = ["检索", "总结"]
    retrieval_focus = ["text", "table"]
    expected_output_format = "answer"
    entities = ["NaFePO4"]


def test_plan_payload_from_draft_preserves_legacy_chat_keys() -> None:
    payload = plan_payload_from_draft(_PlanDraft())

    assert payload == {
        "task_type": "fact_qa",
        "sub_tasks": ["检索", "总结"],
        "retrieval_focus": ["text", "table"],
        "expected_output_format": "answer",
        "entities": ["NaFePO4"],
    }


def test_answer_node_reuses_plan_payload_helper_for_state_plan(monkeypatch) -> None:
    class FakeAnswerer:
        def answer(self, **kwargs):
            return AnswerDraft(text="ok", result={"answer": "ok"})

    monkeypatch.setattr(answer_node_module, "get_stream_writer", lambda: (lambda _: None))
    answer = make_answer_node(FakeAnswerer())  # type: ignore[arg-type]
    plan = _PlanDraft()

    output = answer(
        {
            "query": "q",
            "plan_draft": plan,
            "retrieved_context": RetrievedContext(documents=[], citations=[]),
            "messages": [],
            "long_term_context": "",
        }
    )

    assert output["plan"] == plan_payload_from_draft(plan)


def test_workflow_passes_thread_id_to_langgraph_config() -> None:
    workflow = ResearchWorkflow(
        planner=None,
        retriever=None,
        answerer=None,
        verifier=None,
    )  # type: ignore[arg-type]
    compiled = RecordingCompiledGraph()
    workflow._graph = compiled  # type: ignore[assignment]

    answer = workflow.invoke(
        ResearchChatRequest(query="什么是钠离子电池？", session_id="thread-42")
    )

    assert answer.result["answer"] == "hello"
    assert compiled.last_config == {"configurable": {"thread_id": "thread-42"}}


def test_invoke_state_returns_compiled_graph_state() -> None:
    workflow = ResearchWorkflow(
        planner=None,
        retriever=None,
        answerer=None,
        verifier=None,
    )  # type: ignore[arg-type]
    compiled = RecordingCompiledGraph()
    workflow._graph = compiled  # type: ignore[assignment]

    state = workflow.invoke_state(ResearchChatRequest(query="什么是钠离子电池？"))

    assert state["final_answer"].result["answer"] == "hello"
    assert compiled.last_state is not None
    assert compiled.last_config == {"configurable": {"thread_id": "anonymous"}}


def test_answer_from_state_reads_final_answer_object() -> None:
    workflow = ResearchWorkflow(
        planner=None,
        retriever=None,
        answerer=None,
        verifier=None,
    )  # type: ignore[arg-type]

    answer = workflow.answer_from_state(
        {
            "final_answer": ResearchAnswer(
                task_type=TaskType.FACT_QA,
                plan=ChatPlan(
                    sub_tasks=["检索"],
                    retrieval_focus=["text"],
                    expected_output_format="answer",
                ),
                result={"answer": "phase-2"},
                citations=[],
                traces=[],
            )
        }
    )

    assert answer.result["answer"] == "phase-2"


def test_finalize_node_emits_final_answer_payload() -> None:
    finalize = make_finalize_node()
    citations = [Citation(source_name="paper-a", page=3, modality="text")]

    state = {
        "plan_draft": PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["检索"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        ),
        "retrieved_context": RetrievedContext(documents=[], citations=citations),
        "answer_draft": AnswerDraft(text="ok", result={"answer": "ok"}),
        "trust_report": {"answer_supported": False},
    }

    output = finalize(state)

    assert "final_answer" in output
    assert output["final_answer"].result == {"answer": "ok"}
    assert output["final_answer"].trust_report is not None
    assert output["final_answer"].trust_report.answer_supported is False
    assert output["final_answer"].citations == citations
    assert output["messages"][0].content == "ok"


def test_finalize_node_preserves_accumulated_traces() -> None:
    finalize = make_finalize_node()
    state = {
        "plan_draft": PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["检索"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        ),
        "retrieved_context": RetrievedContext(documents=[], citations=[]),
        "answer_draft": AnswerDraft(text="ok", result={"answer": "ok"}),
        "traces": [
            {"name": "planner", "detail": "task_type=fact_qa", "status": "completed"},
            {"name": "retrieve", "detail": "documents=2", "status": "completed"},
        ],
    }

    output = finalize(state)

    assert [trace.model_dump(mode="python") for trace in output["final_answer"].traces] == state["traces"]


def test_finalize_node_does_not_append_pre_answer_mcp_observations_to_primary_answer_field() -> None:
    finalize = make_finalize_node()
    state = {
        "plan_draft": PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["检索"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        ),
        "retrieved_context": RetrievedContext(documents=[], citations=[]),
        "answer_draft": AnswerDraft(text="base answer", result={"answer": "base answer"}),
        "mcp_observations": [
            {"source": "brave-search", "content": "external evidence A", "metadata": {}},
            {"source": "papers", "content": "external evidence B", "metadata": {}},
        ],
        "traces": [],
    }

    output = finalize(state)

    assert output["final_answer"].result["answer"] == "base answer"
    assert "外部 MCP 补充信息" not in output["final_answer"].result["answer"]
    assert output["messages"][0].content == "base answer"


def test_retrieve_node_appends_trace_and_passes_mode() -> None:
    captured: dict[str, object] = {}

    class FakeRetriever:
        def retrieve(self, *, query: str, plan, mode: str | None = None):
            captured["query"] = query
            captured["mode"] = mode
            return RetrievedContext(documents=[], citations=[])

    retrieve = make_retrieve_node(FakeRetriever())  # type: ignore[arg-type]
    plan = PlanSchema(
        task_type=TaskType.FACT_QA,
        sub_tasks=["检索"],
        retrieval_focus=["text"],
        expected_output_format="answer",
        entities=[],
    )

    output = retrieve({"query": "q", "mode": "dense", "plan_draft": plan, "traces": []})

    assert captured == {"query": "q", "mode": "dense"}
    assert output["traces"] == [
        {"name": "retrieve", "detail": "mode=dense, documents=0", "status": "completed"}
    ]


def test_verify_node_replaces_retrieved_context_when_verifier_returns_refined_context() -> None:
    class FakeVerifier:
        def verify(self, *, query: str, answer: AnswerDraft, retrieved: RetrievedContext, plan, mode: str | None = None):
            return VerificationOutcome(
                trust_report=None,
                revised_answer=None,
                refined_retrieved=RetrievedContext(
                    documents=[Document(page_content="refined doc", metadata={"source_name": "paper-b"})],
                    citations=[],
                ),
                crag=CRAGContext(decision="ambiguous", refined_docs_count=1),
            )

    verify = make_verify_node(FakeVerifier())  # type: ignore[arg-type]
    plan = PlanSchema(
        task_type=TaskType.FACT_QA,
        sub_tasks=["检索"],
        retrieval_focus=["text"],
        expected_output_format="answer",
        entities=[],
    )

    output = verify(
        {
            "query": "q",
            "mode": "dense",
            "plan_draft": plan,
            "answer_draft": AnswerDraft(text="ok", result={"answer": "ok"}),
            "retrieved_context": RetrievedContext(
                documents=[Document(page_content="old doc", metadata={"source_name": "paper-a"})],
                citations=[],
            ),
            "traces": [],
        }
    )

    assert [doc.page_content for doc in output["retrieved_context"].documents] == ["refined doc"]
    assert output["crag"] == {"decision": "ambiguous", "refined_docs_count": 1}


def test_finalize_node_emits_graph_rag_payload() -> None:
    finalize = make_finalize_node()

    state = {
        "plan_draft": PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["检索"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        ),
        "retrieved_context": RetrievedContext(
            documents=[],
            citations=[],
            graph_rag=GraphRAGContext(
                entities=["Na3V2(PO4)3"],
                community_summaries=["社区 #1: NASICON 材料容量稳定"],
                graph_context="知识图谱检索结果：Na3V2(PO4)3 --[has_property]--> 118 mAh g-1",
            ),
        ),
        "answer_draft": AnswerDraft(text="ok", result={"answer": "ok"}),
        "trust_report": {"answer_supported": True},
    }

    output = finalize(state)

    assert output["final_answer"].graph_rag == {
        "entities": ["Na3V2(PO4)3"],
        "community_summaries": ["社区 #1: NASICON 材料容量稳定"],
        "graph_context": "知识图谱检索结果：Na3V2(PO4)3 --[has_property]--> 118 mAh g-1",
    }
    assert output["graph_rag"] == {
        "entities": ["Na3V2(PO4)3"],
        "community_summaries": ["社区 #1: NASICON 材料容量稳定"],
        "graph_context": "知识图谱检索结果：Na3V2(PO4)3 --[has_property]--> 118 mAh g-1",
    }


def test_finalize_node_omits_empty_graph_rag_payload() -> None:
    finalize = make_finalize_node()

    state = {
        "plan_draft": PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["检索"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        ),
        "retrieved_context": RetrievedContext(
            documents=[],
            citations=[],
            graph_rag=GraphRAGContext(),
        ),
        "answer_draft": AnswerDraft(text="ok", result={"answer": "ok"}),
        "trust_report": {"answer_supported": True},
    }

    output = finalize(state)

    assert output["final_answer"].graph_rag is None
    assert output["graph_rag"] is None


def test_verification_outcome_carries_revised_answer_and_sidecars() -> None:
    outcome = VerificationOutcome(
        trust_report=TrustReport(
            answer_supported=True,
            confidence=0.8,
            judge_mode="llm_judge",
        ),
        revised_answer=AnswerDraft(text="revised", result={"answer": "revised"}),
        crag=CRAGContext(decision="ambiguous", refined_docs_count=2),
        self_rag=[
            SelfRAGReflection(
                claim="claim",
                is_supported=False,
                reasoning="weak",
                action="revise",
            )
        ],
    )

    assert outcome.revised_answer is not None
    assert outcome.crag is not None
    assert outcome.self_rag[0].action == "revise"


def test_phase5_sidecar_payload_shapes_stay_aligned() -> None:
    reflection = SelfRAGReflection(
        claim="claim",
        is_supported=True,
        reasoning="covered",
        action="keep",
    )
    answer = ResearchAnswer(
        task_type=TaskType.FACT_QA,
        plan=ChatPlan(),
        result={"answer": "ok"},
        citations=[],
        crag=CRAGContext(decision="correct", refined_docs_count=1).to_payload(),
        self_rag=[reflection.to_payload()],
        llm_judge=[
            {
                "claim": "claim",
                "verdict": "supported",
                "evidence_ids": [1],
                "reasoning": "matched",
            }
        ],
    )

    assert answer.crag == {"decision": "correct", "refined_docs_count": 1}
    assert answer.self_rag == [
        {
            "claim": "claim",
            "is_supported": True,
            "reasoning": "covered",
            "action": "keep",
        }
    ]
    assert answer.llm_judge == [
        {
            "claim": "claim",
            "verdict": "supported",
            "evidence_ids": [1],
            "reasoning": "matched",
        }
    ]


def test_verify_node_forwards_verification_outcome_sidecars_into_state() -> None:
    class OutcomeVerifier:
        def verify(
            self,
            *,
            query: str,
            answer: AnswerDraft,
            retrieved: RetrievedContext,
            plan,
            mode: str | None = None,
        ) -> VerificationOutcome:
            assert query == ""
            assert answer.text == "draft"
            return VerificationOutcome(
                trust_report=TrustReport(
                    answer_supported=True,
                    confidence=0.9,
                    judge_mode="llm_judge",
                ),
                revised_answer=AnswerDraft(text="revised", result={"answer": "revised"}),
                crag=CRAGContext(decision="ambiguous", refined_docs_count=2),
                self_rag=[
                    SelfRAGReflection(
                        claim="claim",
                        is_supported=False,
                        reasoning="thin support",
                        action="revise",
                    )
                ],
                llm_judge=[],
            )

    verify = make_verify_node(OutcomeVerifier())

    output = verify(
        {
            "plan_draft": PlanSchema(
                task_type=TaskType.FACT_QA,
                sub_tasks=["检索"],
                retrieval_focus=["text"],
                expected_output_format="answer",
                entities=[],
            ),
            "answer_draft": AnswerDraft(text="draft", result={"answer": "draft"}),
            "retrieved_context": RetrievedContext(documents=[], citations=[]),
        }
    )

    assert output["answer_draft"] == AnswerDraft(text="revised", result={"answer": "revised"})
    assert output["result"] == {"answer": "revised"}
    assert output["trust_report"] is not None
    assert output["trust_report"]["answer_supported"] is True
    assert output["trust_report"]["confidence"] == 0.9
    assert output["trust_report"]["judge_mode"] == "llm_judge"
    assert output["crag"] == {"decision": "ambiguous", "refined_docs_count": 2}
    assert output["self_rag"] == [
        {
            "claim": "claim",
            "is_supported": False,
            "reasoning": "thin support",
            "action": "revise",
        }
    ]
    assert output["llm_judge"] == []


def test_verification_outcome_sidecars_survive_verify_node_into_finalize() -> None:
    class OutcomeVerifier:
        def verify(
            self,
            *,
            query: str,
            answer: AnswerDraft,
            retrieved: RetrievedContext,
            plan,
            mode: str | None = None,
        ) -> VerificationOutcome:
            assert query == ""
            return VerificationOutcome(
                trust_report=TrustReport(
                    answer_supported=True,
                    confidence=0.9,
                    judge_mode="llm_judge",
                ),
                revised_answer=AnswerDraft(text="revised", result={"answer": "revised"}),
                crag=CRAGContext(decision="ambiguous", refined_docs_count=2),
                self_rag=[
                    SelfRAGReflection(
                        claim="claim",
                        is_supported=False,
                        reasoning="thin support",
                        action="revise",
                    )
                ],
                llm_judge=[],
            )

    verify = make_verify_node(OutcomeVerifier())
    finalize = make_finalize_node()
    base_state = {
        "plan_draft": PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["检索"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        ),
        "retrieved_context": RetrievedContext(documents=[], citations=[]),
        "answer_draft": AnswerDraft(text="draft", result={"answer": "draft"}),
    }

    verified_state = {**base_state, **verify(base_state)}
    output = finalize(verified_state)

    assert output["final_answer"].result == {"answer": "revised"}
    assert output["final_answer"].trust_report is not None
    assert output["final_answer"].crag == {"decision": "ambiguous", "refined_docs_count": 2}
    assert output["crag"] == {"decision": "ambiguous", "refined_docs_count": 2}
    assert output["final_answer"].self_rag == [
        {
            "claim": "claim",
            "is_supported": False,
            "reasoning": "thin support",
            "action": "revise",
        }
    ]
    assert output["self_rag"] == [
        {
            "claim": "claim",
            "is_supported": False,
            "reasoning": "thin support",
            "action": "revise",
        }
    ]
    assert output["final_answer"].llm_judge == []
    assert output["llm_judge"] == []


class TransitionalPlannerService:
    def plan(self, *, query: str, messages: list[Any]) -> PlanSchema:
        return PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["检索证据", "生成回答"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=["sodium-ion cathodes"],
        )




class TransitionalRetrievalService:
    def retrieve(self, **_: object) -> RetrievedContext:
        return RetrievedContext()


class TransitionalLegacyService:
    def answer(self, **_: object) -> AnswerDraft:
        text = "Layered oxides and Prussian blue analogs are common."
        return AnswerDraft(text=text, result={"answer": text})

    def verify(
        self,
        *,
        query: str,
        answer: AnswerDraft,
        retrieved: RetrievedContext,
        plan,
        mode: str | None = None,
    ) -> VerificationOutcome:
        return VerificationOutcome(
            trust_report=TrustReport(
                answer_supported=True,
                evidence_overlap=0.7,
                unique_sources=1,
                recommendation="supported",
                confidence=0.7,
                judge_mode="keyword",
                claim_verdicts=[],
            )
        )


def test_workflow_real_assembled_graph_keeps_legacy_payload() -> None:
    planner = TransitionalPlannerService()
    service = TransitionalLegacyService()
    retriever = TransitionalRetrievalService()
    workflow = ResearchWorkflow(
        planner=planner,
        retriever=retriever,
        answerer=service,
        verifier=service,
    )  # type: ignore[arg-type]

    answer = workflow.invoke(ResearchChatRequest(query="What are sodium-ion cathodes?"))

    assert answer.plan.sub_tasks
    assert answer.result


def test_container_disables_answer_llm_when_provider_is_none() -> None:
    settings = AppSettings.model_validate({
        "CHAT_PRIMARY_PROVIDER": "none",
    })
    container = Container(settings=settings)
    draft = container.answer_service.answer(
        query="What are sodium-ion cathodes?",
        plan=PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["retrieve evidence", "write answer"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        ),
        retrieved=RetrievedContext(documents=[]),
        messages=[],
    )

    assert "No evidence was retrieved" in draft.text


def test_container_keeps_answer_llm_enabled_when_provider_is_empty(monkeypatch) -> None:
    settings = AppSettings.model_validate({
        "CHAT_PRIMARY_PROVIDER": "",
    })
    container = Container(settings=settings)

    class DummyModel:
        def invoke(self, _: object):
            return type("Chunk", (), {"content": "LLM default path"})()

    monkeypatch.setattr(container.chat_model_registry, "get", lambda role: DummyModel())

    draft = container.answer_service.answer(
        query="What are sodium-ion cathodes?",
        plan=PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["retrieve evidence", "write answer"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        ),
        retrieved=RetrievedContext(documents=[]),
        messages=[],
    )

    assert draft.result == {"answer": "LLM default path"}


class ExplodingCheckpointerFactory:
    def __init__(self) -> None:
        self.calls = 0

    def build(self):
        self.calls += 1
        raise RuntimeError("boom")


def test_container_degrades_to_stateless_workflow_when_checkpointer_init_fails() -> None:
    container = Container(settings=AppSettings(memory_enabled=True))
    exploding_factory = ExplodingCheckpointerFactory()
    container.__dict__["checkpointer_factory"] = exploding_factory

    workflow = container.research_workflow

    assert isinstance(workflow, ResearchWorkflow)
    assert exploding_factory.calls == 1


def test_container_uses_dedicated_checkpointer_factory_for_memory_runtime(monkeypatch) -> None:
    class RecordingFactory:
        instances: list[RecordingFactory] = []

        def __init__(self, settings: AppSettings) -> None:
            self.settings = settings
            self.build_calls = 0
            type(self).instances.append(self)

        def build(self):
            self.build_calls += 1
            return None

    monkeypatch.setattr(containers_module, "LangGraphMySQLCheckpointerFactory", RecordingFactory)
    container = Container(settings=AppSettings(memory_enabled=True))

    workflow_factory = container.checkpointer_factory
    runtime_factory = container.memory_runtime._checkpointer_factory

    assert workflow_factory is not runtime_factory
    assert len(RecordingFactory.instances) == 2

    _ = container.research_workflow
    _ = container.memory_runtime.session_status()

    assert workflow_factory.build_calls == 1
    assert runtime_factory.build_calls == 1


class RecordingMemoryRuntime:
    def __init__(self) -> None:
        self.loaded_user_ids: list[str] = []
        self.remembered_payloads: list[dict[str, object]] = []
        self.prompt_text = "【用户长期记忆】Na layered oxides dislike moisture."

    def load_for_prompt(self, *, user_id: str) -> LoadedMemoryContext:
        self.loaded_user_ids.append(user_id)
        return LoadedMemoryContext(
            memories=[{"memory_type": "fact", "content": "Na layered oxides dislike moisture."}],
            prompt_text=self.prompt_text,
        )

    def remember_answer(
        self,
        *,
        user_id: str,
        query: str,
        answer: ResearchAnswer,
        trust_report: TrustReport | None,
    ) -> None:
        self.remembered_payloads.append(
            {
                "user_id": user_id,
                "query": query,
                "answer": answer,
                "trust_report": trust_report,
            }
        )


class StubPlanner:
    def plan(self, *, query: str, messages: list[object]) -> PlanSchema:
        return PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["检索"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        )


class StubRetriever:
    def retrieve(self, *, query: str, plan: object, mode: str | None = None) -> RetrievedContext:
        return RetrievedContext(documents=[], citations=[])


class RecordingAnswerer:
    def __init__(self) -> None:
        self.memory_context: str | None = None

    def answer(
        self,
        *,
        query: str,
        plan: object,
        retrieved: RetrievedContext,
        messages: list[object],
        memory_context: str = "",
        evidence_policy: dict[str, object] | None = None,
        mcp_observations: list[dict[str, object]] | None = None,
        on_token: object | None = None,
    ) -> AnswerDraft:
        assert evidence_policy is None or isinstance(evidence_policy, dict)
        assert mcp_observations is None or isinstance(mcp_observations, list)
        self.memory_context = memory_context
        return AnswerDraft(text="answer", result={"answer": "answer"})


class StubVerifier:
    def verify(
        self,
        *,
        query: str,
        answer: AnswerDraft,
        retrieved: RetrievedContext,
        plan,
        mode: str | None = None,
    ) -> VerificationOutcome:
        assert isinstance(query, str)
        return VerificationOutcome()


def test_workflow_loads_memory_context_and_remembers_final_answer() -> None:
    memory = RecordingMemoryRuntime()
    answerer = RecordingAnswerer()
    workflow = ResearchWorkflow(
        planner=StubPlanner(),
        retriever=StubRetriever(),
        answerer=answerer,
        verifier=StubVerifier(),
        memory=memory,
    )

    answer = workflow.invoke(
        ResearchChatRequest(
            query="What is sodium layered oxide stability?",
            session_id="thread-9",
            user_id="alice",
        )
    )

    assert answer.result["answer"] == "answer"
    assert memory.loaded_user_ids == ["alice"]
    assert answerer.memory_context == "【用户长期记忆】Na layered oxides dislike moisture."
    assert memory.remembered_payloads[0]["user_id"] == "alice"


def test_workflow_uses_legacy_long_term_memory_prompt_banner() -> None:
    memory = RecordingMemoryRuntime()
    memory.prompt_text = "【用户长期记忆（历史关键结论，仅供参考，不能替代当前证据）】\n1. [fact] Na layered oxides dislike moisture."
    answerer = RecordingAnswerer()
    workflow = ResearchWorkflow(
        planner=StubPlanner(),
        retriever=StubRetriever(),
        answerer=answerer,
        verifier=StubVerifier(),
        memory=memory,
    )

    workflow.invoke(ResearchChatRequest(query="hello", user_id="alice", session_id="thread-1"))

    assert (
        answerer.memory_context
        == "【用户长期记忆（历史关键结论，仅供参考，不能替代当前证据）】\n1. [fact] Na layered oxides dislike moisture."
    )


def test_load_memory_node_is_non_fatal_when_memory_runtime_raises() -> None:
    class ExplodingMemoryRuntime:
        def load_for_prompt(self, *, user_id: str) -> LoadedMemoryContext:
            raise RuntimeError("boom")

    node = make_load_memory_node(ExplodingMemoryRuntime())

    output = node({"user_id": "alice"})

    assert output == {"long_term_memories": [], "long_term_context": ""}


def test_remember_memory_node_is_non_fatal_when_memory_runtime_raises() -> None:
    class ExplodingMemoryRuntime:
        def remember_answer(
            self,
            *,
            user_id: str,
            query: str,
            answer: ResearchAnswer,
            trust_report: TrustReport | None,
        ) -> None:
            raise RuntimeError("boom")

    node = make_remember_memory_node(ExplodingMemoryRuntime())
    answer = ResearchAnswer(
        task_type=TaskType.FACT_QA,
        plan=ChatPlan(
            sub_tasks=["检索"],
            retrieval_focus=["text"],
            expected_output_format="answer",
        ),
        result={"answer": "answer"},
        citations=[],
        traces=[],
    )

    output = node({"user_id": "alice", "query": "hello", "final_answer": answer})

    assert output == {}


class DummyMCPRuntime:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []

    def collect(self, *, query: str, retrieval_focus: list[str]):
        self.calls.append((query, list(retrieval_focus)))
        return [{"source": "mcp", "content": query, "metadata": {"retrieval_focus": list(retrieval_focus)}}]


def test_mcp_node_collects_observations_from_plan() -> None:
    class _MCPPlanDraft(_PlanDraft):
        retrieval_focus = ["web", "text"]

    runtime = DummyMCPRuntime()
    node = make_mcp_node(runtime)

    output = node({"query": "Na cathode", "plan_draft": _MCPPlanDraft(), "traces": []})

    assert output["mcp_observations"] == [{"source": "mcp", "content": "Na cathode", "metadata": {"retrieval_focus": ["web", "text"]}}]
    assert output["traces"] == [
        {"name": "mcp", "detail": "status=ok, observations=1", "status": "completed"}
    ]
    assert runtime.calls == [("Na cathode", ["web", "text"])]


def test_mcp_node_noops_without_plan() -> None:
    runtime = DummyMCPRuntime()
    node = make_mcp_node(runtime)

    output = node({"query": "Na cathode", "traces": []})

    assert output == {
        "mcp_observations": [],
        "traces": [{"name": "mcp", "detail": "skipped=no-plan", "status": "completed"}],
    }
    assert runtime.calls == []


def test_should_run_mcp_only_for_enabled_external_focus() -> None:
    assert should_run_mcp(mcp_enabled=True, retrieval_focus=["web"]) is True
    assert should_run_mcp(mcp_enabled=True, retrieval_focus=["text"]) is False
    assert should_run_mcp(mcp_enabled=False, retrieval_focus=["web"]) is False


def test_workflow_accepts_mcp_runtime() -> None:
    workflow = ResearchWorkflow(
        planner=None,
        retriever=None,
        answerer=None,
        verifier=None,
        mcp_runtime=DummyMCPRuntime(),
    )  # type: ignore[arg-type]

    assert workflow._mcp_runtime is not None


def test_evidence_gate_node_writes_policy_payload_for_empty_local_retrieval() -> None:
    node = make_evidence_gate_node(
        EvidencePolicySettings(
            no_evidence_policy=NoEvidencePolicy.EXTERNAL_FALLBACK,
            mcp_enabled=True,
            mcp_pre_answer_enabled=True,
        )
    )

    output = node({"retrieved_context": RetrievedContext(), "traces": []})

    assert output["evidence_policy"] == {
        "answer_mode": "refuse",
        "local_evidence_status": "insufficient",
        "external_evidence_status": "skipped",
        "should_run_mcp": True,
        "should_call_llm": False,
        "reason": "local evidence insufficient; pre-answer MCP fallback requested",
    }
    assert output["traces"] == [
        {
            "name": "evidence_gate",
            "detail": "mode=refuse, local=insufficient, external=skipped, run_mcp=True",
            "status": "completed",
        }
    ]


def test_mcp_node_runs_when_evidence_policy_requests_fallback() -> None:
    class FakeMCP:
        enabled = True

        def collect(self, *, query: str, retrieval_focus: list[str]):
            assert query == "q"
            assert retrieval_focus == ["text"]
            return [{"source": "web", "content": "external evidence", "metadata": {}}]

    node = make_mcp_node(FakeMCP())
    output = node(
        {
            "query": "q",
            "plan_draft": PlanSchema(
                task_type=TaskType.FACT_QA,
                sub_tasks=["检索"],
                retrieval_focus=["text"],
                expected_output_format="answer",
                entities=[],
            ),
            "evidence_policy": {
                "answer_mode": "refuse",
                "local_evidence_status": "insufficient",
                "external_evidence_status": "skipped",
                "should_run_mcp": True,
                "should_call_llm": False,
                "reason": "fallback requested",
            },
            "traces": [],
        }
    )

    assert output["mcp_observations"] == [
        {"source": "web", "content": "external evidence", "metadata": {}}
    ]
    assert output["traces"][-1]["detail"] == "status=ok, observations=1"


def test_mcp_node_skips_when_evidence_policy_says_no_fallback() -> None:
    class FakeMCP:
        enabled = True

        def collect(self, *, query: str, retrieval_focus: list[str]):
            raise AssertionError("MCP should not run")

    node = make_mcp_node(FakeMCP())
    output = node(
        {
            "query": "q",
            "plan_draft": PlanSchema(
                task_type=TaskType.FACT_QA,
                sub_tasks=["检索"],
                retrieval_focus=["text"],
                expected_output_format="answer",
                entities=[],
            ),
            "evidence_policy": {
                "answer_mode": "local_grounded",
                "local_evidence_status": "sufficient",
                "external_evidence_status": "skipped",
                "should_run_mcp": False,
                "should_call_llm": True,
                "reason": "local evidence sufficient",
            },
            "traces": [],
        }
    )

    assert output["mcp_observations"] == []
    assert "skipped=policy" in output["traces"][-1]["detail"]


def test_answer_node_passes_evidence_policy_and_mcp_observations(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakeAnswerer:
        def answer(self, **kwargs):
            captured.update(kwargs)
            return AnswerDraft(text="ok", result={"answer": "ok"})

    monkeypatch.setattr(answer_node_module, "get_stream_writer", lambda: (lambda _: None))
    answer = make_answer_node(FakeAnswerer())  # type: ignore[arg-type]
    plan = _PlanDraft()
    evidence_policy = {"answer_mode": "external_grounded", "should_call_llm": True}
    observations = [{"source": "web", "content": "external evidence", "metadata": {}}]

    answer(
        {
            "query": "q",
            "plan_draft": plan,
            "retrieved_context": RetrievedContext(documents=[], citations=[]),
            "messages": [],
            "long_term_context": "",
            "evidence_policy": evidence_policy,
            "mcp_observations": observations,
        }
    )

    assert captured["evidence_policy"] == evidence_policy
    assert captured["mcp_observations"] == observations


def test_mcp_node_updates_evidence_policy_after_collecting_external_evidence() -> None:
    class FakeMCP:
        enabled = True

        def collect(self, *, query: str, retrieval_focus: list[str]):
            return [{"source": "web", "content": "external evidence", "metadata": {}}]

    node = make_mcp_node(FakeMCP())
    output = node(
        {
            "query": "q",
            "plan_draft": PlanSchema(
                task_type=TaskType.FACT_QA,
                sub_tasks=["检索"],
                retrieval_focus=["text"],
                expected_output_format="answer",
                entities=[],
            ),
            "retrieved_context": RetrievedContext(documents=[]),
            "evidence_policy": {
                "answer_mode": "refuse",
                "local_evidence_status": "insufficient",
                "external_evidence_status": "skipped",
                "should_run_mcp": True,
                "should_call_llm": False,
                "reason": "local evidence insufficient; pre-answer MCP fallback requested",
            },
            "traces": [],
        }
    )

    assert output["evidence_policy"]["answer_mode"] == "external_grounded"
    assert output["evidence_policy"]["external_evidence_status"] == "sufficient"
    assert output["evidence_policy"]["should_call_llm"] is True


def test_finalize_node_exposes_evidence_policy_without_appending_pre_answer_mcp() -> None:
    finalize = make_finalize_node()
    state = {
        "plan_draft": PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["检索"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        ),
        "retrieved_context": RetrievedContext(documents=[], citations=[]),
        "answer_draft": AnswerDraft(
            text="external answer",
            result={"answer": "external answer"},
        ),
        "mcp_observations": [
            {"source": "web", "content": "external evidence", "metadata": {}}
        ],
        "evidence_policy": {
            "answer_mode": "external_grounded",
            "local_evidence_status": "insufficient",
            "external_evidence_status": "sufficient",
            "should_run_mcp": False,
            "should_call_llm": True,
            "reason": "external evidence sufficient",
        },
        "traces": [],
    }

    output = finalize(state)

    assert "外部 MCP 补充信息" not in output["final_answer"].result["answer"]
    assert output["final_answer"].evidence_policy == state["evidence_policy"]


def test_mcp_node_does_not_run_from_planner_focus_when_local_evidence_is_sufficient() -> None:
    class FakeMCP:
        enabled = True

        def collect(self, *, query: str, retrieval_focus: list[str]):
            raise AssertionError("MCP should not run when local evidence is sufficient")

    node = make_mcp_node(FakeMCP())
    output = node(
        {
            "query": "q",
            "plan_draft": PlanSchema(
                task_type=TaskType.FACT_QA,
                sub_tasks=["检索"],
                retrieval_focus=["web", "text"],
                expected_output_format="answer",
                entities=[],
            ),
            "evidence_policy": {
                "answer_mode": "local_grounded",
                "local_evidence_status": "sufficient",
                "external_evidence_status": "skipped",
                "should_run_mcp": False,
                "should_call_llm": True,
                "reason": "local evidence sufficient",
            },
            "traces": [],
        }
    )

    assert output["mcp_observations"] == []
    assert "skipped=policy" in output["traces"][-1]["detail"]


def test_verify_node_passes_mcp_observations_to_verifier() -> None:
    captured: dict[str, object] = {}

    class CapturingVerifier:
        def verify(self, **kwargs):
            captured.update(kwargs)
            return VerificationOutcome()

    verify = make_verify_node(CapturingVerifier())  # type: ignore[arg-type]
    observations = [{"source": "web", "content": "external evidence", "metadata": {}}]
    plan = PlanSchema(
        task_type=TaskType.FACT_QA,
        sub_tasks=["检索"],
        retrieval_focus=["text"],
        expected_output_format="answer",
        entities=[],
    )

    verify(
        {
            "query": "q",
            "plan_draft": plan,
            "answer_draft": AnswerDraft(text="external evidence", result={"answer": "external evidence"}),
            "retrieved_context": RetrievedContext(documents=[]),
            "mcp_observations": observations,
        }
    )

    assert captured["mcp_observations"] == observations
