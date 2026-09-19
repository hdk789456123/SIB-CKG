from __future__ import annotations

from pathlib import Path

from langchain_core.documents import Document

from backend.application.research_chat.dto import ResearchChatRequest
from backend.domain.chat import TaskType
from backend.domain.trust import ClaimVerdict
from backend.infrastructure.research.planning import PlanSchema
from backend.infrastructure.research.retrieval import RetrievalService
from backend.infrastructure.research.verification import VerificationService
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.verification.runtime import VerificationRuntimeSettings
from backend.workflows.research.contracts import RetrievedContext, SelfRAGReflection
from backend.workflows.research.graph import ResearchWorkflow


class StubPlanner:
    def plan(self, *, query: str, messages: list[object]):
        return PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["检索", "验证"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        )


class StubAnswerer:
    def answer(
        self,
        *,
        query: str,
        plan,
        retrieved: RetrievedContext,
        messages: list[object],
        memory_context: str = "",
        evidence_policy: dict[str, object] | None = None,
        mcp_observations: list[dict[str, object]] | None = None,
        on_token=None,
    ):
        assert evidence_policy is None or isinstance(evidence_policy, dict)
        assert mcp_observations is None or isinstance(mcp_observations, list)
        return type("Draft", (), {"text": "draft", "result": {"answer": "draft"}})()


class StubJudge:
    def verify(self, *, answer: str, documents: list[Document]):
        return 0.81, [
            ClaimVerdict(
                claim="Layered oxide improves rate capability.",
                verdict="supported",
                evidence_ids=[1],
                reasoning="Evidence[1] supports the claim.",
            )
        ]


class StubSelfRAG:
    def reflect(self, *, query: str, answer: str, documents: list[Document]):
        return "revised answer", [
            SelfRAGReflection(
                claim="Layered oxide improves rate capability.",
                is_supported=False,
                reasoning="rewrite with refined evidence",
                action="revise",
            )
        ]


def _retrieval_runtime() -> RetrievalRuntimeSettings:
    return RetrievalRuntimeSettings(
        project_root=Path("/tmp/sib"),
        data_dir=Path("/tmp/sib/data/raw"),
        processed_dir=Path("/tmp/sib/data/processed"),
        vector_backend="chroma",
        collection_name="papers",
        chroma_dir=Path("/tmp/sib/chroma"),
        milvus_uri="",
        embedding_provider="huggingface",
        embedding_model="embed",
        embedding_device="cpu",
        top_k=4,
        retrieval_mode="hybrid",
        hybrid_alpha=0.6,
        bm25_k1=1.5,
        bm25_b=0.75,
        multimodal_enabled=True,
        image_index_path=Path("/tmp/sib/data/processed/image_index.jsonl"),
        image_embedding_provider="huggingface",
        image_embedding_model="clip",
        image_top_k=2,
        image_score_weight=0.35,
        reranker_enabled=False,
        reranker_provider="huggingface",
        reranker_model="reranker",
        hyde_enabled=False,
        openai_api_key="",
        openai_base_url="",
        chat_primary_provider="none",
        chat_primary_model="",
        vision_primary_provider="",
        vision_primary_model="",
        graph_retrieval_enabled=False,
        graph_community_algorithm="louvain",
        graph_retrieval_top_k=4,
    )


def _verification_runtime() -> VerificationRuntimeSettings:
    return VerificationRuntimeSettings(
        self_rag_enabled=True,
        self_rag_max_reflections=2,
        crag_enabled=True,
        crag_confidence_high=0.9,
        crag_confidence_low=0.2,
        llm_judge_enabled=True,
    )


def test_workflow_preserves_mode_specific_retrieval_and_verification_sidecars(monkeypatch) -> None:
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.search_text_documents",
        lambda query, runtime, top_k=6, mode=None: [
            Document(
                page_content=f"{mode or 'hybrid'} evidence",
                metadata={
                    "modality": "text",
                    "chunk_id": "c1",
                    "retrieval_channel": mode or "hybrid",
                    "source_name": "paper-a",
                },
            )
        ],
    )
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_table_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_figure_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_equation_documents", lambda *args, **kwargs: [])
    monkeypatch.setattr("backend.infrastructure.research.retrieval.search_image_documents", lambda *args, **kwargs: [])

    retriever = RetrievalService(_retrieval_runtime())
    verifier = VerificationService(
        runtime=_verification_runtime(),
        retriever=retriever,
        judge=StubJudge(),
        self_rag=StubSelfRAG(),
    )
    workflow = ResearchWorkflow(
        planner=StubPlanner(),
        retriever=retriever,
        answerer=StubAnswerer(),
        verifier=verifier,
    )

    answer = workflow.invoke(ResearchChatRequest(query="hello", mode="dense"))

    assert answer.result == {"answer": "revised answer"}
    assert answer.trust_report is not None
    assert answer.trust_report.judge_mode == "llm_judge"
    assert answer.crag == {"decision": "ambiguous", "refined_docs_count": 1}
    assert answer.self_rag == [
        {
            "claim": "Layered oxide improves rate capability.",
            "is_supported": False,
            "reasoning": "rewrite with refined evidence",
            "action": "revise",
        }
    ]
    assert any(trace.detail.startswith("mode=dense") for trace in answer.traces)
