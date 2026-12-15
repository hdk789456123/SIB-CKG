from __future__ import annotations

from types import SimpleNamespace

from langchain_core.documents import Document

from backend.domain.chat import TaskType
from backend.domain.citation import Citation
from backend.workflows.research.contracts import RetrievedContext
from backend.workflows.research.nodes.graph_query import (
    GraphQueryResult,
    make_graph_query_node,
    row_to_document,
)


def test_graph_query_keeps_existing_citations_and_adds_deduplicated_graph_sources() -> None:
    existing = Citation(source_name="Original paper", source_title="Original paper", page=2, modality="text")
    context = RetrievedContext(documents=[Document(page_content="old")], citations=[existing])

    class Tool:
        def query(self, question: str) -> GraphQueryResult:
            row = {
                "material": "NVP", "property": "specific_capacity", "value": 130, "unit": "mAh/g",
                "paper_id": "P101", "paper_title": "Graph paper", "page": 4,
                "evidence_modality": "table", "table_id": "Table 2", "section": "Results",
                "evidence_id": "P101:c1", "evidence": ["NVP delivers 130 mAh/g at 1C."],
            }
            return GraphQueryResult(status="ok", rows=[row, {**row, "value": 125}], method="template")

    state = {
        "query": "capacity?", "plan_draft": SimpleNamespace(task_type=TaskType.QUANTITATIVE),
        "retrieved_context": context,
    }
    result = make_graph_query_node(Tool())(state)
    retrieved = result["retrieved_context"]
    assert retrieved.citations[0] == existing
    assert len(retrieved.citations) == 2
    graph_citation = retrieved.citations[1]
    assert isinstance(graph_citation, Citation)
    assert graph_citation.source_title == "Graph paper"
    assert graph_citation.original_source_name == "P101"
    assert graph_citation.page == 4
    assert graph_citation.modality == "table"
    assert graph_citation.table_id == "Table 2"
    assert graph_citation.section == "Results"
    assert retrieved.documents[0].metadata["evidence_id"] == "P101:c1"
    assert "130 mAh/g" in retrieved.documents[0].page_content
    assert context.citations == [existing]  # original state is not mutated


def test_graph_citation_does_not_duplicate_existing_source_at_same_location() -> None:
    existing = Citation(
        source_name="Graph paper", source_title="Graph paper", display_name="Graph paper",
        page=4, modality="text",
    )

    class Tool:
        def query(self, question: str) -> GraphQueryResult:
            return GraphQueryResult(status="ok", rows=[{
                "paper_id": "P101", "paper_title": "Graph paper", "page": 4,
                "value": 130, "evidence": ["130 mAh/g"],
            }])

    result = make_graph_query_node(Tool())({
        "query": "q", "plan_draft": SimpleNamespace(task_type=TaskType.QUANTITATIVE),
        "retrieved_context": RetrievedContext(citations=[existing]),
    })
    assert result["retrieved_context"].citations == [existing]


def test_graph_document_uses_paper_id_when_title_is_missing() -> None:
    document = row_to_document({"paper_id": "P101", "evidence": ["a quote"]}, 0, "template")
    assert document.metadata["source_title"] == "P101"
    assert document.metadata["original_source_name"] == "P101"
    assert document.metadata["modality"] == "text"


def test_unsupported_graph_result_does_not_add_documents_or_citations() -> None:
    context = RetrievedContext(documents=[Document(page_content="old")])

    class Tool:
        def query(self, question: str) -> GraphQueryResult:
            return GraphQueryResult(status="unsupported", method="template:unsupported")

    result = make_graph_query_node(Tool())({
        "query": "q", "plan_draft": SimpleNamespace(task_type=TaskType.QUANTITATIVE),
        "retrieved_context": context,
    })
    assert "retrieved_context" not in result
    assert "status=unsupported" in result["traces"][-1]["detail"]
