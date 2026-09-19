from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.rerank import rerank_documents


class _FailingEncoder:
    def predict(self, pairs):
        raise RuntimeError("predict failed")


def test_rerank_documents_falls_back_to_original_order_on_predict_failure(monkeypatch) -> None:
    docs = [
        Document(page_content="doc-1", metadata={"id": 1}),
        Document(page_content="doc-2", metadata={"id": 2}),
        Document(page_content="doc-3", metadata={"id": 3}),
    ]

    monkeypatch.setattr(
        "backend.infrastructure.retrieval.rerank.get_cross_encoder",
        lambda model_name: _FailingEncoder(),
    )

    reranked = rerank_documents(
        query="test query",
        documents=docs,
        model_name="test-reranker",
        top_k=2,
    )

    assert reranked == docs[:2]


def test_rerank_documents_falls_back_when_encoder_construction_fails(monkeypatch) -> None:
    docs = [
        Document(page_content="doc-1", metadata={"id": 1}),
        Document(page_content="doc-2", metadata={"id": 2}),
        Document(page_content="doc-3", metadata={"id": 3}),
    ]

    def _raise(model_name: str):
        raise RuntimeError("encoder init failed")

    monkeypatch.setattr("backend.infrastructure.retrieval.rerank.get_cross_encoder", _raise)

    reranked = rerank_documents(
        query="test query",
        documents=docs,
        model_name="test-reranker",
        top_k=2,
    )

    assert reranked == docs[:2]
