from __future__ import annotations

from types import SimpleNamespace

from langchain_core.documents import Document

from backend.domain.chat import TaskType
from backend.domain.citation import Citation
from backend.infrastructure.research.answering import AnswerService
from backend.infrastructure.research.retrieval import RetrievalService
from backend.infrastructure.research.verification import VerificationService
from backend.infrastructure.retrieval.graph_retrieval import retrieve_graph_context
from backend.infrastructure.verification.runtime import VerificationRuntimeSettings
from backend.workflows.research.contracts import GraphRAGContext
from backend.workflows.research.nodes.finalize import make_finalize_node


def _graph_document(**overrides: object) -> Document:
    return Document(
        page_content="NVP delivers 118 mAh/g at 1 C.",
        metadata={
            "source_name": "A study of NVP",
            "title": "A study of NVP",
            "modality": "graph_context",
            "evidence_modality": "text",
            "graph_schema": "kg-v2.0",
            "paper_id": "P058",
            "doi": "10.1234/nvp",
            "evidence_id": "P058:e1",
            "chunk_id": "P058:c1",
            "evidence_quote": "NVP delivers 118 mAh/g at 1 C.",
            **overrides,
        },
    )


def _retrieve(monkeypatch, *, graph_documents: list[Document], text_documents: list[Document] | None = None):
    runtime = SimpleNamespace(
        retrieval_mode="hybrid", image_top_k=3, image_score_weight=0.35, reranker_enabled=False,
    )
    service = RetrievalService(runtime)
    monkeypatch.setattr(service, "_search", lambda **kwargs: {
        "text": text_documents or [], "table": [], "figure": [], "image": [], "equation": [],
    })
    context = GraphRAGContext(graph_context="graph context", evidence_documents=graph_documents)
    monkeypatch.setattr(
        "backend.infrastructure.research.retrieval.retrieve_graph_context", lambda *args: context,
    )
    plan = SimpleNamespace(task_type=TaskType.FACT_QA, retrieval_focus=["text"], sub_tasks=[], entities=[])
    return service.retrieve(query="NVP capacity", plan=plan)


def test_graph_context_preserves_native_documents_and_all_provenance(monkeypatch, tmp_path) -> None:
    document = _graph_document(
        modality="figure", figure_id="P058:fig1", image_sha256="sha256", model="vision-test",
        prompt_version="fig-v1", reading_confidence="low", measurement_eligible=False,
        numeric_use_allowed=False,
    )
    monkeypatch.setattr(
        "backend.infrastructure.retrieval.graph_retrieval.graph_rag_retrieve",
        lambda *args, **kwargs: ([document], ["NVP"], []),
    )
    runtime = SimpleNamespace(
        graph_retrieval_enabled=True, graph_v2_dir=None, processed_dir=tmp_path,
        graph_community_algorithm="louvain", graph_retrieval_top_k=3,
    )

    context = retrieve_graph_context("NVP capacity", runtime)

    assert context is not None
    assert context.evidence_documents == [document]
    assert context.evidence_documents[0] is document
    assert context.to_payload()["evidence_documents"] == [
        {"page_content": document.page_content, "metadata": document.metadata},
    ]
    assert context.evidence_documents[0].metadata["measurement_eligible"] is False


def test_legacy_graph_context_payload_and_empty_semantics_stay_compatible() -> None:
    context = GraphRAGContext(entities=["NVP"], community_summaries=["overview"], graph_context="relation")
    assert context.to_payload() == {
        "entities": ["NVP"], "community_summaries": ["overview"], "graph_context": "relation",
    }
    assert not context.is_empty()
    assert GraphRAGContext().is_empty()
    assert not GraphRAGContext(evidence_documents=[_graph_document()]).is_empty()


def test_graph_only_retrieval_has_citations_without_changing_ordinary_document_channels(monkeypatch) -> None:
    document = _graph_document()
    context = _retrieve(monkeypatch, graph_documents=[document])

    assert context.documents == []
    assert context.extracted_records == []
    assert context.retrieved_by_tool == {"text": [], "table": [], "figure": [], "image": [], "equation": []}
    assert len(context.citations) == 1
    citation = context.citations[0]
    assert citation.source_name == citation.source_title == "A study of NVP"
    assert citation.original_source_name == citation.paper_id == "P058"
    assert citation.doi == "10.1234/nvp"
    assert citation.chunk_id == "P058:c1"
    assert citation.evidence_id == "P058:e1"
    assert citation.evidence_quote == document.metadata["evidence_quote"]
    assert citation.modality == "text"


def test_graph_citations_preserve_normal_citations_and_dedupe_publication_locations(monkeypatch) -> None:
    normal = Document(
        page_content="Ordinary evidence.",
        metadata={"source_name": "A study of NVP", "modality": "text", "page": 4, "section": "Results"},
    )
    graph = _graph_document(page=4, section="Results")
    other = _graph_document(
        source_name="Another paper", title="Another paper", paper_id="P059",
        evidence_id="P059:e1", chunk_id="P059:c1", page=5,
    )
    baseline = _retrieve(monkeypatch, graph_documents=[], text_documents=[normal])
    context = _retrieve(monkeypatch, graph_documents=[graph, other, other], text_documents=[normal])

    assert context.documents == baseline.documents
    assert context.citations[0] == Citation(source_name="A study of NVP", page=4, section="Results", modality="text")
    assert len(context.citations) == 2
    assert context.citations[1].source_title == "Another paper"


def test_different_publications_with_same_title_are_not_collapsed(monkeypatch) -> None:
    documents = [_graph_document(), _graph_document(paper_id="P059", doi="10.1234/other")]
    context = _retrieve(monkeypatch, graph_documents=documents)
    assert len(context.citations) == 2
    assert [citation.paper_id for citation in context.citations] == ["P058", "P059"]


def test_distinct_graph_chunks_remain_citeable_when_pages_are_unavailable(monkeypatch) -> None:
    documents = [_graph_document(), _graph_document(chunk_id="P058:c2", evidence_id="P058:e2")]
    context = _retrieve(monkeypatch, graph_documents=[*documents, documents[0]])
    assert [citation.chunk_id for citation in context.citations] == ["P058:c1", "P058:c2"]


def test_untraceable_community_summaries_do_not_invent_publication_citations(monkeypatch) -> None:
    documents = [
        Document(page_content="Community summary", metadata={"source_name": "GraphRAG-Community", "modality": "graph_context"}),
        Document(page_content="Community background", metadata={
            "source_name": "GraphRAG-Community", "paper_id": "P001", "evidence_id": "e1", "page": 3,
        }),
        Document(page_content="Unsourced graph relation", metadata={"source_name": "knowledge_graph", "evidence_id": "e1"}),
        Document(page_content="Paper overview without evidence", metadata={"source_name": "A paper", "paper_id": "P001"}),
    ]
    context = _retrieve(monkeypatch, graph_documents=documents)
    assert context.citations == []
    assert context.graph_rag.evidence_documents == documents


def test_graph_only_answer_exposes_source_and_evidence_ids_with_figure_limits(monkeypatch) -> None:
    figure = _graph_document(
        modality="figure", evidence_modality="figure", figure_id="P058:fig1",
        image_sha256="sha256", reading_confidence="low", model_reading_confidence="high",
        measurement_eligible=False, numeric_use_allowed=False,
    )
    context = _retrieve(monkeypatch, graph_documents=[figure])
    service = AnswerService(None, enable_llm=False)
    plan = SimpleNamespace(task_type=TaskType.FACT_QA, retrieval_focus=["text"], sub_tasks=[], entities=[])

    draft = service.answer(query="NVP figure", plan=plan, retrieved=context, messages=[])

    assert "No evidence was retrieved" not in draft.text
    assert "A study of NVP" in draft.text
    assert "paper_id=P058" in draft.text
    assert "chunk_id=P058:c1" in draft.text
    assert "evidence_id=P058:e1" in draft.text
    assert "10.1234/nvp" in draft.text
    assert "reading_confidence=low" in draft.text
    assert "numeric_use_allowed=False" in draft.text
    assert context.citations[0].figure_id == "P058:fig1"
    assert context.citations[0].reading_confidence == "low"
    assert context.citations[0].numeric_use_allowed is False


def test_fallback_can_answer_from_preserved_graph_documents_without_flattened_text(monkeypatch) -> None:
    context = _retrieve(monkeypatch, graph_documents=[_graph_document()])
    context.graph_rag.graph_context = ""
    service = AnswerService(None, enable_llm=False)
    plan = SimpleNamespace(task_type=TaskType.FACT_QA, retrieval_focus=["text"], sub_tasks=[], entities=[])
    draft = service.answer(query="NVP capacity", plan=plan, retrieved=context, messages=[])
    assert "No evidence was retrieved" not in draft.text
    assert "NVP delivers 118 mAh/g" in draft.text
    assert "evidence_id=P058:e1" in draft.text


def test_llm_prompt_and_final_answer_keep_graph_provenance(monkeypatch) -> None:
    context = _retrieve(monkeypatch, graph_documents=[_graph_document()])
    calls: list[object] = []

    def invoke(messages):
        calls.extend(messages)
        return SimpleNamespace(content="NVP delivers 118 mAh/g (P058).")

    service = AnswerService(SimpleNamespace(get=lambda role: SimpleNamespace(invoke=invoke)))
    plan = SimpleNamespace(
        task_type=TaskType.FACT_QA, retrieval_focus=["text"], sub_tasks=[], entities=[],
        expected_output_format="answer",
    )
    draft = service.answer(query="NVP capacity", plan=plan, retrieved=context, messages=[])
    prompt = "\n".join(str(message.content) for message in calls)
    assert "Traceable graph evidence" in prompt
    assert "paper_id=P058" in prompt
    assert "evidence_id=P058:e1" in prompt
    assert "NVP delivers 118 mAh/g at 1 C." in prompt

    final = make_finalize_node()({
        "plan_draft": plan, "retrieved_context": context, "answer_draft": draft,
    })["final_answer"].model_dump(mode="json")
    assert final["citations"][0]["evidence_id"] == "P058:e1"
    assert final["citations"][0]["paper_id"] == "P058"
    assert final["graph_rag"]["evidence_documents"][0]["metadata"]["chunk_id"] == "P058:c1"


def test_verification_accepts_traceable_graph_original_evidence(monkeypatch) -> None:
    document = _graph_document()
    context = _retrieve(monkeypatch, graph_documents=[document])
    service = VerificationService(VerificationRuntimeSettings(
        self_rag_enabled=False, self_rag_max_reflections=2, crag_enabled=False,
        crag_confidence_high=0.7, crag_confidence_low=0.3, llm_judge_enabled=False,
    ))
    outcome = service.verify(
        query="NVP capacity", answer=SimpleNamespace(text=document.page_content),
        retrieved=context, plan=SimpleNamespace(task_type=TaskType.FACT_QA),
    )
    assert outcome.trust_report.answer_supported is True
    assert outcome.trust_report.unique_sources == 1


def test_verification_does_not_use_community_or_model_read_figure_as_numeric_support(monkeypatch) -> None:
    document = _graph_document(modality="figure", evidence_modality="figure", numeric_use_allowed=False)
    context = _retrieve(monkeypatch, graph_documents=[document, Document(
        page_content=document.page_content, metadata={"source_name": "GraphRAG-Community"},
    )])
    service = VerificationService(VerificationRuntimeSettings(
        self_rag_enabled=False, self_rag_max_reflections=2, crag_enabled=False,
        crag_confidence_high=0.7, crag_confidence_low=0.3, llm_judge_enabled=False,
    ))
    outcome = service.verify(
        query="NVP capacity", answer=SimpleNamespace(text=document.page_content),
        retrieved=context, plan=SimpleNamespace(task_type=TaskType.FACT_QA),
    )
    assert outcome.trust_report.answer_supported is False
    assert outcome.trust_report.unique_sources == 0
    assert context.citations  # Figure provenance stays citeable as qualified supplemental context.
