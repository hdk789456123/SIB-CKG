from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.rerank import rerank_documents


class _FailingEncoder:
    def predict(self, pairs):
        raise RuntimeError("predict failed")


def test_rerank_documents_forwards_device_to_cross_encoder(monkeypatch) -> None:
    """The reranker runs on the retrieval hot path, so it must honour the configured device."""
    observed: dict[str, object] = {}

    class _Encoder:
        def predict(self, pairs):
            return [0.5 for _ in pairs]

    def _capture(model_name: str, device: str = "") -> _Encoder:
        observed["model_name"] = model_name
        observed["device"] = device
        return _Encoder()

    monkeypatch.setattr("backend.infrastructure.retrieval.rerank.get_cross_encoder", _capture)

    rerank_documents(
        query="test query",
        documents=[Document(page_content="doc-1", metadata={})],
        model_name="test-reranker",
        top_k=1,
        device="mps",
    )

    assert observed == {"model_name": "test-reranker", "device": "mps"}


def test_rerank_documents_defaults_to_empty_device_when_unset(monkeypatch) -> None:
    observed: dict[str, object] = {}

    class _Encoder:
        def predict(self, pairs):
            return [0.5 for _ in pairs]

    def _capture(model_name: str, device: str = "") -> _Encoder:
        observed["device"] = device
        return _Encoder()

    monkeypatch.setattr("backend.infrastructure.retrieval.rerank.get_cross_encoder", _capture)

    rerank_documents(
        query="test query",
        documents=[Document(page_content="doc-1", metadata={})],
        model_name="test-reranker",
        top_k=1,
    )

    assert observed["device"] == ""


def test_rerank_documents_falls_back_to_original_order_on_predict_failure(monkeypatch) -> None:
    docs = [
        Document(page_content="doc-1", metadata={"id": 1}),
        Document(page_content="doc-2", metadata={"id": 2}),
        Document(page_content="doc-3", metadata={"id": 3}),
    ]

    monkeypatch.setattr(
        "backend.infrastructure.retrieval.rerank.get_cross_encoder",
        lambda *args, **kwargs: _FailingEncoder(),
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

    def _raise(*args, **kwargs):
        raise RuntimeError("encoder init failed")

    monkeypatch.setattr("backend.infrastructure.retrieval.rerank.get_cross_encoder", _raise)

    reranked = rerank_documents(
        query="test query",
        documents=docs,
        model_name="test-reranker",
        top_k=2,
    )

    assert reranked == docs[:2]
