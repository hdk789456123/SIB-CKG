from __future__ import annotations

import inspect

from langchain_core.documents import Document

from backend.config.containers import Container
from backend.config.settings import AppSettings
from backend.domain.chat import TaskType
from backend.domain.trust import ClaimVerdict
from backend.infrastructure.research.planning import PlanSchema
from backend.infrastructure.research.verification import (
    RegistryJudgeAdapter,
    RegistrySelfRAGAdapter,
    VerificationService,
    _extract_json_payload,
)
from backend.infrastructure.verification.runtime import VerificationRuntimeSettings
from backend.workflows.research.contracts import AnswerDraft, RetrievedContext, SelfRAGReflection


def _runtime(**overrides: object) -> VerificationRuntimeSettings:
    values: dict[str, object] = {
        "self_rag_enabled": False,
        "self_rag_max_reflections": 2,
        "crag_enabled": False,
        "crag_confidence_high": 0.7,
        "crag_confidence_low": 0.3,
        "llm_judge_enabled": False,
    }
    values.update(overrides)
    return VerificationRuntimeSettings(**values)


def _plan() -> PlanSchema:
    return PlanSchema(
        task_type=TaskType.FACT_QA,
        sub_tasks=["检索", "验证"],
        retrieval_focus=["text"],
        expected_output_format="answer",
        entities=[],
    )


class StubJudge:
    def verify(self, *, answer: str, documents: list[Document]) -> tuple[float, list[ClaimVerdict]]:
        return 0.78, [
            ClaimVerdict(
                claim="Layered oxide improves rate capability.",
                verdict="supported",
                evidence_ids=[1],
                reasoning="Evidence[1] supports the claim.",
            )
        ]


class StubSelfRAG:
    def reflect(self, *, query: str, answer: str, documents: list[Document]):
        return (
            "revised answer",
            [],
        )


def test_verification_service_returns_verification_outcome_with_sidecars() -> None:
    service = VerificationService(
        runtime=_runtime(
            self_rag_enabled=True,
            crag_enabled=True,
            llm_judge_enabled=True,
        ),
        judge=StubJudge(),
        self_rag=StubSelfRAG(),
    )

    outcome = service.verify(
        query="What about layered oxides?",
        answer=AnswerDraft(text="draft", result={"answer": "draft"}),
        retrieved=RetrievedContext(
            documents=[
                Document(
                    page_content="Layered oxide improves rate capability.",
                    metadata={"source_name": "paper-a"},
                )
            ]
        ),
        plan=_plan(),
    )

    assert outcome.trust_report is not None
    assert outcome.trust_report.judge_mode == "llm_judge"
    assert outcome.revised_answer is not None
    assert outcome.revised_answer.text == "revised answer"
    assert outcome.revised_answer.result == {"answer": "revised answer"}
    assert outcome.crag is not None
    assert outcome.crag.decision == "correct"
    assert outcome.llm_judge[0].verdict == "supported"


def test_verification_service_limits_self_rag_reflections_by_runtime() -> None:
    class StubSelfRAGWithMultipleReflections:
        def reflect(self, *, query: str, answer: str, documents: list[Document]):
            return (
                "revised answer",
                [
                    SelfRAGReflection(
                        claim="first",
                        is_supported=False,
                        reasoning="r1",
                        action="revise",
                    ),
                    SelfRAGReflection(
                        claim="second",
                        is_supported=False,
                        reasoning="r2",
                        action="revise",
                    ),
                ],
            )

    service = VerificationService(
        runtime=_runtime(
            self_rag_enabled=True,
            self_rag_max_reflections=1,
        ),
        self_rag=StubSelfRAGWithMultipleReflections(),
    )

    outcome = service.verify(
        query="What about layered oxides?",
        answer=AnswerDraft(text="draft", result={"answer": "draft"}),
        retrieved=RetrievedContext(
            documents=[
                Document(
                    page_content="Layered oxide improves rate capability.",
                    metadata={"source_name": "paper-a"},
                )
            ]
        ),
        plan=_plan(),
    )

    assert outcome.revised_answer is not None
    assert [reflection.claim for reflection in outcome.self_rag] == ["first"]


def test_verification_service_retries_retrieval_for_ambiguous_crag_and_returns_refined_context() -> None:
    class StubRetriever:
        def __init__(self) -> None:
            self.calls: list[dict[str, object]] = []

        def retrieve(self, *, query: str, plan, mode: str | None = None) -> RetrievedContext:
            self.calls.append({"query": query, "mode": mode, "task_type": plan.task_type.value})
            return RetrievedContext(
                documents=[
                    Document(
                        page_content="Layered oxide improves rate capability.",
                        metadata={"source_name": "paper-b"},
                    )
                ]
            )

    retriever = StubRetriever()
    service = VerificationService(
        runtime=_runtime(crag_enabled=True, crag_confidence_high=0.9, crag_confidence_low=0.2),
        retriever=retriever,
    )
    plan = PlanSchema(
        task_type=TaskType.FACT_QA,
        sub_tasks=["检索", "验证"],
        retrieval_focus=["text"],
        expected_output_format="answer",
        entities=[],
    )

    outcome = service.verify(
        query="What about layered oxides?",
        answer=AnswerDraft(text="draft", result={"answer": "draft"}),
        retrieved=RetrievedContext(
            documents=[Document(page_content="weak evidence", metadata={"source_name": "paper-a"})]
        ),
        plan=plan,
        mode="dense",
    )

    assert retriever.calls == [{"query": "What about layered oxides?", "mode": "dense", "task_type": "fact_qa"}]
    assert outcome.refined_retrieved is not None
    assert outcome.crag is not None
    assert outcome.crag.refined_docs_count == 1


def test_verification_service_uses_refined_context_for_self_rag_and_judge() -> None:
    class StubRetriever:
        def retrieve(self, *, query: str, plan, mode: str | None = None) -> RetrievedContext:
            return RetrievedContext(
                documents=[
                    Document(
                        page_content="Layered oxide improves rate capability.",
                        metadata={"source_name": "paper-b"},
                    )
                ]
            )

    class RefinedStubJudge:
        def verify(self, *, answer: str, documents: list[Document]):
            assert documents[0].page_content == "Layered oxide improves rate capability."
            return 0.78, [
                ClaimVerdict(
                    claim="Layered oxide improves rate capability.",
                    verdict="supported",
                    evidence_ids=[1],
                    reasoning="Evidence[1] supports the claim.",
                )
            ]

    class RefinedStubSelfRAG:
        def reflect(self, *, query: str, answer: str, documents: list[Document]):
            assert documents[0].page_content == "Layered oxide improves rate capability."
            return "revised answer", [
                SelfRAGReflection(
                    claim="Layered oxide improves rate capability.",
                    is_supported=False,
                    reasoning="needs revision",
                    action="revise",
                )
            ]

    service = VerificationService(
        runtime=_runtime(self_rag_enabled=True, crag_enabled=True, llm_judge_enabled=True, crag_confidence_high=0.9),
        retriever=StubRetriever(),
        judge=RefinedStubJudge(),
        self_rag=RefinedStubSelfRAG(),
    )
    plan = PlanSchema(
        task_type=TaskType.FACT_QA,
        sub_tasks=["检索", "验证"],
        retrieval_focus=["text"],
        expected_output_format="answer",
        entities=[],
    )

    outcome = service.verify(
        query="What about layered oxides?",
        answer=AnswerDraft(text="draft", result={"answer": "draft"}),
        retrieved=RetrievedContext(documents=[Document(page_content="weak evidence", metadata={"source_name": "paper-a"})]),
        plan=plan,
        mode="hybrid",
    )

    assert outcome.revised_answer is not None
    assert outcome.trust_report is not None
    assert outcome.trust_report.judge_mode == "llm_judge"
    assert outcome.llm_judge[0].verdict == "supported"


def test_verification_service_scores_with_keyword_support_module() -> None:
    service = VerificationService(runtime=_runtime())

    outcome = service.verify(
        query="How well are sodium-ion cathodes supported?",
        answer=AnswerDraft(
            text="Sodium-ion cathodes improve cycle life and safety.",
            result={"answer": "Sodium-ion cathodes improve cycle life and safety."},
        ),
        retrieved=RetrievedContext(
            documents=[
                Document(
                    page_content="Sodium-ion cathodes improve cycle life and safety in lab tests.",
                    metadata={"source_name": "paper-a"},
                )
            ]
        ),
        plan=_plan(),
    )

    trust = outcome.trust_report
    assert trust is not None
    assert trust.answer_supported is True
    assert trust.confidence == trust.evidence_overlap
    assert trust.judge_mode == "keyword"
    assert outcome.crag is None
    assert outcome.revised_answer is None
    assert outcome.self_rag == []
    assert outcome.llm_judge == []


def test_verification_service_returns_default_unsupported_without_documents() -> None:
    service = VerificationService(
        runtime=_runtime(
            self_rag_enabled=True,
            crag_enabled=True,
            llm_judge_enabled=True,
        ),
        judge=StubJudge(),
        self_rag=StubSelfRAG(),
    )

    outcome = service.verify(
        query="answer",
        answer=AnswerDraft(text="answer", result={"answer": "answer"}),
        retrieved=RetrievedContext(documents=[]),
        plan=_plan(),
    )

    trust = outcome.trust_report
    assert trust is not None
    assert trust.answer_supported is False
    assert trust.evidence_overlap == 0.0
    assert trust.unique_sources == 0
    assert "No evidence retrieved" in trust.recommendation
    assert outcome.crag is not None
    assert outcome.crag.decision == "incorrect"
    assert outcome.revised_answer is None
    assert outcome.self_rag == []
    assert outcome.llm_judge == []


def test_verification_service_has_no_settings_loader_dependency() -> None:
    params = inspect.signature(VerificationService).parameters
    assert "settings_loader" not in params


def test_extract_json_payload_returns_first_balanced_object() -> None:
    payload = _extract_json_payload(
        'preface {"claims": [], "overall_confidence": 0.78} trailing {"ignored": true}'
    )

    assert payload == {"claims": [], "overall_confidence": 0.78}


def test_registry_judge_adapter_logs_and_degrades_when_model_invocation_fails(caplog) -> None:
    class ExplodingModel:
        def invoke(self, _: object):
            raise RuntimeError("judge boom")

    class FakeRegistry:
        def is_configured(self, _: object) -> bool:
            return True

        def get(self, _: object, **options: object) -> ExplodingModel:
            return ExplodingModel()

    adapter = RegistryJudgeAdapter(FakeRegistry())  # type: ignore[arg-type]

    with caplog.at_level("WARNING"):
        confidence, verdicts = adapter.verify(
            answer="draft",
            documents=[Document(page_content="evidence", metadata={"source_name": "paper-a"})],
        )

    assert confidence == 0.0
    assert verdicts == []
    assert "judge" in caplog.text.lower()


def test_registry_self_rag_adapter_logs_and_degrades_when_model_invocation_fails(caplog) -> None:
    class ExplodingModel:
        def invoke(self, _: object):
            raise RuntimeError("self-rag boom")

    class FakeRegistry:
        def is_configured(self, _: object) -> bool:
            return True

        def get(self, _: object, **options: object) -> ExplodingModel:
            return ExplodingModel()

    adapter = RegistrySelfRAGAdapter(FakeRegistry())  # type: ignore[arg-type]

    with caplog.at_level("WARNING"):
        revised, reflections = adapter.reflect(
            query="What about layered oxides?",
            answer="draft",
            documents=[Document(page_content="evidence", metadata={"source_name": "paper-a"})],
        )

    assert revised == "draft"
    assert reflections == []
    assert "self-rag" in caplog.text.lower()


def test_container_wires_verification_service_with_runtime() -> None:
    container = Container(
        AppSettings(
            self_rag_enabled=True,
            llm_judge_enabled=True,
            crag_enabled=True,
            chat_primary_provider="none",
        )
    )

    service = container.verification_service

    assert isinstance(service, VerificationService)


def test_verification_service_uses_mcp_observations_as_external_evidence() -> None:
    service = VerificationService(runtime=_runtime())

    outcome = service.verify(
        query="What external result is available?",
        answer=AnswerDraft(text="external evidence supports layered oxides", result={"answer": "external evidence supports layered oxides"}),
        retrieved=RetrievedContext(documents=[]),
        plan=_plan(),
        mcp_observations=[{"source": "web", "content": "external evidence supports layered oxides", "metadata": {}}],
    )

    trust = outcome.trust_report
    assert trust is not None
    assert trust.answer_supported is True
    assert trust.unique_sources == 1
    assert "No evidence retrieved" not in trust.recommendation


def test_final_revised_answer_is_judged_instead_of_original_draft() -> None:
    class AnswerAwareJudge:
        def verify(self, *, answer, documents):
            return 0.9, [ClaimVerdict(
                claim=answer, verdict="not_supported" if answer == "revised answer" else "supported",
                evidence_ids=[], reasoning="Answer-specific judgment",
            )]

    outcome = VerificationService(
        runtime=_runtime(self_rag_enabled=True, llm_judge_enabled=True, crag_enabled=True),
        judge=AnswerAwareJudge(), self_rag=StubSelfRAG(),
    ).verify(query="q", answer=AnswerDraft(text="draft", result={"answer": "draft"}),
             retrieved=RetrievedContext(documents=[Document(page_content="draft evidence")]), plan=_plan())
    assert outcome.revised_answer.text == "revised answer"
    assert outcome.llm_judge[0].claim == outcome.revised_answer.text
    assert outcome.trust_report.answer_supported is False


def test_keyword_fallback_scores_final_revised_answer_when_judge_unavailable() -> None:
    class UnavailableJudge:
        def verify(self, *, answer, documents):
            return 0.0, []

    outcome = VerificationService(
        runtime=_runtime(self_rag_enabled=True, llm_judge_enabled=True),
        judge=UnavailableJudge(), self_rag=StubSelfRAG(),
    ).verify(query="q", answer=AnswerDraft(text="sodium capacity", result={"answer": "sodium capacity"}),
             retrieved=RetrievedContext(documents=[Document(page_content="sodium capacity")]), plan=_plan())
    assert outcome.trust_report.judge_mode == "keyword"
    assert outcome.trust_report.answer_supported is False
    assert outcome.trust_report.evidence_overlap == 0.0
