from __future__ import annotations

from langchain_core.documents import Document

from backend.infrastructure.retrieval.vectorstores import (
    add_documents_to_store_in_batches,
    sanitize_documents_for_vector_store,
)


def test_sanitize_documents_for_vector_store_removes_empty_collections_and_serializes_nested_values() -> None:
    documents = [
        Document(
            page_content="sodium cathode",
            metadata={
                "source_name": "Paper title",
                "chunk_index": 1,
                "figure_ref_mentions": [],
                "table_rows": [["sample", "capacity"], ["NaFePO4", "120 mAh g-1"]],
                "scores": [0.1, 0.2],
                "extra": {"family": "polyanion"},
                "none_value": None,
            },
        )
    ]

    sanitized = sanitize_documents_for_vector_store(documents)

    assert sanitized[0].page_content == "sodium cathode"
    assert sanitized[0].metadata["source_name"] == "Paper title"
    assert sanitized[0].metadata["chunk_index"] == 1
    assert "figure_ref_mentions" not in sanitized[0].metadata
    assert "none_value" not in sanitized[0].metadata
    assert sanitized[0].metadata["table_rows"] == '[["sample", "capacity"], ["NaFePO4", "120 mAh g-1"]]'
    assert sanitized[0].metadata["scores"] == "[0.1, 0.2]"
    assert sanitized[0].metadata["extra"] == '{"family": "polyanion"}'


def test_add_documents_to_store_in_batches_respects_batch_size() -> None:
    class FakeStore:
        def __init__(self) -> None:
            self.calls: list[tuple[list[Document], list[str]]] = []

        def add_documents(self, documents: list[Document], ids: list[str]) -> None:
            self.calls.append((documents, ids))

    documents = [
        Document(page_content=f"chunk {index}", metadata={"chunk_id": f"id-{index}"})
        for index in range(5)
    ]
    store = FakeStore()

    add_documents_to_store_in_batches(store, documents, ids=[f"id-{index}" for index in range(5)], batch_size=2)

    assert [len(call_documents) for call_documents, _ in store.calls] == [2, 2, 1]
    assert [call_ids for _, call_ids in store.calls] == [["id-0", "id-1"], ["id-2", "id-3"], ["id-4"]]


def test_embedding_sequence_length_is_applied_without_mutating_default_cache(monkeypatch):
    from types import SimpleNamespace

    from backend.infrastructure.retrieval import vectorstores

    def fake_embedding(**kwargs):
        return SimpleNamespace(_client=SimpleNamespace(max_seq_length=8192))

    monkeypatch.setattr(vectorstores, 'HuggingFaceEmbeddings', fake_embedding)
    vectorstores.build_embeddings.cache_clear()
    try:
        default = vectorstores.build_embeddings('test-model', 'cpu')
        limited = vectorstores.build_embeddings('test-model', 'cpu', 1024)
        assert limited._client.max_seq_length == 1024
        assert default._client.max_seq_length == 8192
    finally:
        vectorstores.build_embeddings.cache_clear()
