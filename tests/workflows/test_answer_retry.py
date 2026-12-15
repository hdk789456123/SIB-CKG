from __future__ import annotations

from types import SimpleNamespace

import pytest
from langchain_core.documents import Document

from backend.application.research_chat.dto import ResearchChatRequest
from backend.application.research_chat.service import ResearchChatService
from backend.config.containers import Container
from backend.config.settings import AppSettings
from backend.config.v2_features import V2FeatureSettings
from backend.domain.chat import TaskType
from backend.domain.citation import Citation
from backend.domain.trust import ClaimVerdict, TrustReport
from backend.infrastructure.research.answering import AnswerService
from backend.infrastructure.research.planning import PlanSchema
from backend.infrastructure.research.verification import VerificationService
from backend.infrastructure.verification.runtime import VerificationRuntimeSettings
from backend.workflows.research.contracts import (
    AnswerDraft,
    GraphRAGContext,
    RetrievedContext,
    VerificationOutcome,
)
from backend.workflows.research.graph import ResearchWorkflow
from backend.workflows.research.policies.evidence import EvidencePolicySettings, NoEvidencePolicy


class Planner:
    def plan(self, **kwargs):
        return PlanSchema(task_type=TaskType.FACT_QA, sub_tasks=["retrieve", "answer"],
                          retrieval_focus=["text"], expected_output_format="answer", entities=["NVP"])


class Retriever:
    def __init__(self, context=None):
        self.context = context if context is not None else RetrievedContext(
            documents=[Document(page_content="NVP capacity is 118 mAh/g.", metadata={"source_name": "P058"})],
            citations=[Citation(source_name="NVP study", paper_id="P058", chunk_id="c1", evidence_id="e1")],
            graph_rag=GraphRAGContext(entities=["NVP"], graph_context="NVP evidence"),
        )
        self.calls = 0

    def retrieve(self, **kwargs):
        self.calls += 1
        return self.context


class Answerer:
    def __init__(self, *, fail=False):
        self.calls = []
        self.fail = fail

    def answer(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) == 2 and self.fail:
            raise RuntimeError("fake rewrite failure")
        text = "initial answer" if len(self.calls) == 1 else "revised answer"
        return AnswerDraft(text=text, result={"answer": text})


class Verifier:
    def __init__(self, *, supported_after_retry=True, missing_report=False):
        self.calls = []
        self.supported_after_retry = supported_after_retry
        self.missing_report = missing_report

    def verify(self, *, answer, allow_refinement=True, **kwargs):
        self.calls.append({"answer": answer.text, "allow_refinement": allow_refinement, **kwargs})
        supported = self.supported_after_retry and len(self.calls) > 1
        return VerificationOutcome(trust_report=None if self.missing_report else TrustReport(
            answer_supported=supported, confidence=0.9, unique_sources=1, judge_mode="llm_judge",
            recommendation="Supported" if supported else "Capacity claim lacks matching evidence",
            claim_verdicts=[ClaimVerdict(claim=answer.text, verdict="supported" if supported else "not_supported",
                                       evidence_ids=[1],
                                       reasoning="matched source" if supported else "The answer states a value that is absent from the cited quote.",
                                       failure_type=None if supported else "answer_correctable")],
        ))


def _workflow(*, answerer=None, verifier=None, retriever=None, enabled=True, policy=None):
    return ResearchWorkflow(planner=Planner(), retriever=retriever or Retriever(), answerer=answerer or Answerer(),
                            verifier=verifier or Verifier(), answer_retry_enabled=enabled, evidence_policy_settings=policy)


def test_default_off_preserves_single_pass_behavior() -> None:
    answerer, verifier = Answerer(), Verifier()
    workflow = ResearchWorkflow(planner=Planner(), retriever=Retriever(), answerer=answerer, verifier=verifier)
    result = workflow.invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == len(verifier.calls) == 1
    assert verifier.calls[0]["allow_refinement"] is True
    assert "rewrite_answer" not in workflow._graph.get_graph().nodes
    assert "answer_retry" not in result.result
    assert "verification_attempts" not in result.result


def test_failed_verification_rewrites_once_with_same_evidence_and_feedback() -> None:
    answerer, verifier, retriever = Answerer(), Verifier(), Retriever()
    result = _workflow(answerer=answerer, verifier=verifier, retriever=retriever).invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == len(verifier.calls) == 2
    assert retriever.calls == 1
    assert [call["allow_refinement"] for call in verifier.calls] == [False, False]
    assert answerer.calls[0]["retrieved"] is answerer.calls[1]["retrieved"] is retriever.context
    assert answerer.calls[1]["evidence_policy"] == answerer.calls[0]["evidence_policy"]
    assert answerer.calls[1]["mcp_observations"] == answerer.calls[0]["mcp_observations"]
    feedback = str(answerer.calls[1]["messages"][-1].content)
    assert all(value in feedback for value in (
        "initial answer", "Capacity claim lacks matching evidence", "absent from the cited quote", "not evidence",
    ))
    assert answerer.calls[1]["on_token"] is None
    assert result.result["answer"] == "revised answer"
    assert result.trust_report.answer_supported is True
    assert result.citations == retriever.context.citations
    assert result.graph_rag == retriever.context.graph_rag.to_payload()
    assert result.result["answer_retry"]["attempts"] == 1
    assert result.result["answer_retry"]["status"] == "supported"
    attempts = result.result["verification_attempts"]
    assert [item["phase"] for item in attempts] == ["initial", "rewrite"]
    assert "absent from the cited quote" in attempts[0]["trust_report"]["claim_verdicts"][0]["reasoning"]
    assert attempts[1]["trust_report"]["answer_supported"] is True


def test_second_failure_exits_with_failed_report_after_exactly_one_rewrite() -> None:
    answerer, verifier = Answerer(), Verifier(supported_after_retry=False)
    result = _workflow(answerer=answerer, verifier=verifier).invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == len(verifier.calls) == 2
    assert result.trust_report.answer_supported is False
    assert result.result["answer"] == "revised answer"
    assert result.result["answer_retry"]["status"] == "unsupported"
    assert "Capacity claim lacks matching evidence" in result.result["answer_retry"]["reason"]
    assert len(result.result["verification_attempts"]) == 2


def test_rewrite_failure_keeps_original_answer_report_and_sources() -> None:
    answerer, verifier, retriever = Answerer(fail=True), Verifier(), Retriever()
    result = _workflow(answerer=answerer, verifier=verifier, retriever=retriever).invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == 2 and len(verifier.calls) == 1
    assert result.result["answer"] == "initial answer"
    assert result.trust_report.answer_supported is False
    assert result.citations == retriever.context.citations
    assert result.result["answer_retry"]["status"] == "failed"
    assert result.result["answer_retry"]["error_type"] == "RuntimeError"


@pytest.mark.parametrize("missing_report", [False, True])
def test_no_evidence_or_missing_verdict_skips_rewrite(missing_report) -> None:
    answerer, verifier = Answerer(), Verifier(missing_report=missing_report)
    result = _workflow(answerer=answerer, verifier=verifier,
                       retriever=Retriever() if missing_report else Retriever(RetrievedContext())).invoke(
                           ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == len(verifier.calls) == 1
    assert result.result["answer_retry"]["attempts"] == 0
    assert result.result["answer_retry"]["status"] == "skipped"


def test_ungrounded_mode_does_not_retry() -> None:
    answerer = Answerer()
    result = _workflow(answerer=answerer, retriever=Retriever(RetrievedContext()), policy=EvidencePolicySettings(
        no_evidence_policy=NoEvidencePolicy.ANSWER_WITH_WARNING, allow_ungrounded_answer=True,
    )).invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == 1
    assert result.result["answer_retry"]["status"] == "skipped"


def test_custom_verifier_without_explicit_assessment_control_is_not_called_twice() -> None:
    calls = []

    class LegacyVerifier:
        def verify(self, **kwargs):
            calls.append(kwargs)
            return VerificationOutcome(trust_report=TrustReport(answer_supported=False, unique_sources=1))

    answerer = Answerer()
    result = _workflow(answerer=answerer, verifier=LegacyVerifier()).invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == len(calls) == 1
    assert "allow_refinement" not in calls[0]
    assert "rewrite_answer" not in _workflow(answerer=Answerer(), verifier=LegacyVerifier())._graph.get_graph().nodes
    assert "answer_retry" not in result.result


def test_real_verifier_judges_twice_without_internal_self_rag_or_crag() -> None:
    retriever, calls = Retriever(), {"self_rag": 0, "judge": []}

    class SelfRAG:
        def reflect(self, **kwargs):
            calls["self_rag"] += 1
            raise AssertionError("assessment-only must not rewrite internally")

    class Judge:
        def verify(self, *, answer, documents):
            calls["judge"].append(answer)
            return 0.9, [ClaimVerdict(
                claim=answer, verdict="supported" if answer == "revised answer" else "not_supported",
                evidence_ids=[1], reasoning="The answer states a value that is absent from the cited quote.",
                failure_type=None if answer == "revised answer" else "answer_correctable",
            )]

    verifier = VerificationService(VerificationRuntimeSettings(
        self_rag_enabled=True, self_rag_max_reflections=2, crag_enabled=True,
        crag_confidence_high=0.9, crag_confidence_low=0.3, llm_judge_enabled=True,
    ), retriever=retriever, self_rag=SelfRAG(), judge=Judge())
    result = _workflow(verifier=verifier, retriever=retriever).invoke(ResearchChatRequest(query="NVP capacity"))
    assert calls["self_rag"] == 0 and calls["judge"] == ["initial answer", "revised answer"]
    assert retriever.calls == 1
    assert result.trust_report.answer_supported is True and result.self_rag == []


def test_actual_answer_service_receives_feedback_and_original_evidence() -> None:
    prompts = []

    class Model:
        def invoke(self, messages):
            prompts.append(messages)
            return SimpleNamespace(content="initial answer" if len(prompts) == 1 else "revised answer")

    result = _workflow(answerer=AnswerService(SimpleNamespace(get=lambda role: Model()))).invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(prompts) == 2
    prompt = "\n".join(str(message.content) for message in prompts[1])
    assert all(value in prompt for value in ("not evidence", "absent from the cited quote", 'source_name="P058"', "NVP capacity is 118 mAh/g."))
    assert result.result["answer"] == "revised answer"


def test_feature_defaults_off_and_container_respects_env(monkeypatch) -> None:
    monkeypatch.delenv("ANSWER_RETRY_ENABLED", raising=False)
    assert V2FeatureSettings(_env_file=None).answer_retry_enabled is False
    monkeypatch.setenv("ANSWER_RETRY_ENABLED", "true")
    container = Container(settings=AppSettings(_env_file=None, chat_primary_provider="none", memory_enabled=False))
    assert {"rewrite_answer", "verify_retry"} <= set(container.research_workflow._graph.get_graph().nodes)


def test_supported_initial_answer_does_not_repeat_generation_or_verification() -> None:
    answerer, verifier = Answerer(), Verifier()

    def verify(*, allow_refinement=True, **kwargs):
        return VerificationOutcome(trust_report=TrustReport(answer_supported=True, unique_sources=1))

    verifier.verify = verify
    result = _workflow(answerer=answerer, verifier=verifier).invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == 1
    assert len(result.result["verification_attempts"]) == 1
    assert result.trust_report.answer_supported is True


def test_stream_delivers_replacement_at_completion_without_concatenating_drafts() -> None:
    class StreamingAnswerer(Answerer):
        def answer(self, **kwargs):
            draft = super().answer(**kwargs)
            if kwargs.get("on_token") is not None:
                kwargs["on_token"](draft.text)
            return draft

    answerer = StreamingAnswerer()
    workflow = _workflow(answerer=answerer)
    events = list(ResearchChatService(workflow).stream(ResearchChatRequest(query="NVP capacity")))
    assert [event.text for event in events if event.event == "token"] == ["initial answer"]
    done = [event for event in events if event.event == "done"]
    assert len(done) == 1
    assert done[0].response.result["answer"] == "revised answer"
    assert done[0].response.trust_report.answer_supported is True
    assert done[0].response.result["answer_retry"]["attempts"] == 1


def test_empty_rewrite_retains_original_failed_answer() -> None:
    class EmptyAnswerer(Answerer):
        def answer(self, **kwargs):
            draft = super().answer(**kwargs)
            return draft if len(self.calls) == 1 else AnswerDraft(text="  ", result={"answer": "  "})

    verifier = Verifier()
    result = _workflow(answerer=EmptyAnswerer(), verifier=verifier).invoke(ResearchChatRequest(query="NVP capacity"))
    assert result.result["answer"] == "initial answer"
    assert result.result["answer_retry"]["status"] == "failed"
    assert result.trust_report.answer_supported is False
    assert len(verifier.calls) == 1


def test_external_evidence_is_preserved_in_answer_retry_and_verification() -> None:
    class MCP:
        enabled = True

        def collect(self, **kwargs):
            return [{"source": "paper-service", "content": "NVP capacity is 118 mAh/g."}]

    answerer, verifier = Answerer(), Verifier()
    workflow = ResearchWorkflow(
        planner=Planner(), retriever=Retriever(RetrievedContext()), answerer=answerer, verifier=verifier,
        answer_retry_enabled=True, mcp_runtime=MCP(),
        evidence_policy_settings=EvidencePolicySettings(mcp_enabled=True),
    )
    result = workflow.invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == 2
    assert answerer.calls[1]["evidence_policy"]["answer_mode"] == "external_grounded"
    assert answerer.calls[1]["mcp_observations"] == answerer.calls[0]["mcp_observations"]
    assert verifier.calls[1]["mcp_observations"] == answerer.calls[1]["mcp_observations"]
    assert result.trust_report.answer_supported is True


def test_retry_verification_error_returns_unverified_rewrite_without_third_attempt() -> None:
    class ExplodingVerifier(Verifier):
        def verify(self, *, answer, allow_refinement=True, **kwargs):
            if self.calls:
                self.calls.append({"answer": answer.text})
                raise RuntimeError("provider failed")
            return super().verify(answer=answer, allow_refinement=allow_refinement, **kwargs)

    answerer, verifier = Answerer(), ExplodingVerifier()
    result = _workflow(answerer=answerer, verifier=verifier).invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == len(verifier.calls) == 2
    assert result.result["answer"] == "revised answer"
    assert result.trust_report.answer_supported is False
    assert result.result["answer_retry"]["status"] == "verification_failed"
    assert result.result["answer_retry"]["error_type"] == "RuntimeError"
    assert result.result["verification_attempts"][1]["error_type"] == "RuntimeError"
    assert result.result["verification_attempts"][0]["trust_report"]["recommendation"] == "Capacity claim lacks matching evidence"


def test_initial_verification_error_stops_rewriting_but_default_behavior_still_raises() -> None:
    class ExplodingVerifier:
        def verify(self, *, allow_refinement=True, **kwargs):
            raise RuntimeError("provider failed")

    answerer = Answerer()
    result = _workflow(answerer=answerer, verifier=ExplodingVerifier()).invoke(ResearchChatRequest(query="NVP capacity"))
    assert len(answerer.calls) == 1
    assert result.result["answer_retry"]["status"] == "verification_failed"
    assert result.result["answer_retry"]["attempts"] == 0
    assert result.trust_report.answer_supported is False
    assert any(trace.name == "verify" and trace.status == "failed" for trace in result.traces)
    with pytest.raises(RuntimeError, match="provider failed"):
        _workflow(verifier=ExplodingVerifier(), enabled=False).invoke(ResearchChatRequest(query="NVP capacity"))
