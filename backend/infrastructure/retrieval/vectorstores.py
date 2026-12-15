from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import uuid4

from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings

from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings

DEFAULT_VECTORSTORE_WRITE_BATCH_SIZE = 2048


def describe_vectorstore_target(runtime: RetrievalRuntimeSettings) -> dict[str, str]:
    """Describe the configured storage target without implying a dense retrieval leg already exists."""
    storage_target = runtime.milvus_uri if runtime.vector_backend == 'milvus' else str(runtime.chroma_dir)
    return {
        'backend': runtime.vector_backend,
        'collection_name': runtime.collection_name,
        'storage_target': storage_target,
    }


@lru_cache(maxsize=4)
def build_embeddings(
    model_name: str, device: str, max_seq_length: int | None = None
) -> HuggingFaceEmbeddings:
    embeddings = HuggingFaceEmbeddings(
        model_name=model_name,
        model_kwargs={'device': device},
        encode_kwargs={'normalize_embeddings': True},
    )
    if max_seq_length is not None:
        embeddings._client.max_seq_length = max_seq_length
    return embeddings


def _get_embeddings(runtime: RetrievalRuntimeSettings) -> HuggingFaceEmbeddings:
    provider = runtime.embedding_provider.strip().lower()
    if provider != 'huggingface':
        raise ValueError(f'Unsupported embedding provider for indexing: {runtime.embedding_provider}')
    return build_embeddings(
        runtime.embedding_model, runtime.embedding_device, runtime.embedding_max_seq_length
    )


def load_vector_store(runtime: RetrievalRuntimeSettings) -> Any:
    embeddings = _get_embeddings(runtime)
    return make_vector_store(runtime, embeddings)


def make_vector_store(runtime: RetrievalRuntimeSettings, embeddings: HuggingFaceEmbeddings) -> Any:
    if runtime.vector_backend == 'chroma':
        from langchain_chroma import Chroma

        return Chroma(
            collection_name=runtime.collection_name,
            embedding_function=embeddings,
            persist_directory=str(runtime.chroma_dir),
        )

    if runtime.vector_backend == 'milvus':
        from langchain_milvus import Milvus

        return Milvus(
            embedding_function=embeddings,
            connection_args={'uri': runtime.milvus_uri},
            collection_name=runtime.collection_name,
        )

    raise ValueError(f'Unsupported VECTOR_BACKEND: {runtime.vector_backend}')


def _document_ids(documents: list[Document]) -> list[str]:
    ids: list[str] = []
    for document in documents:
        chunk_id = document.metadata.get("chunk_id")
        if isinstance(chunk_id, str) and chunk_id.strip():
            ids.append(chunk_id.strip())
        else:
            ids.append(str(uuid4()))
    return ids


def _delete_existing_documents(store: Any, ids: list[str]) -> None:
    if not ids:
        return
    delete = getattr(store, 'delete', None)
    if callable(delete):
        delete(ids=ids)


def _sanitize_metadata_value(value: Any) -> str | int | float | bool | None:
    if value is None:
        return None
    if isinstance(value, str | int | float | bool):
        return value
    if isinstance(value, (list, tuple, dict)):
        if not value:
            return None
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def sanitize_documents_for_vector_store(documents: list[Document]) -> list[Document]:
    sanitized: list[Document] = []
    for document in documents:
        metadata: dict[str, str | int | float | bool] = {}
        for key, value in document.metadata.items():
            sanitized_value = _sanitize_metadata_value(value)
            if sanitized_value is not None:
                metadata[str(key)] = sanitized_value
        sanitized.append(Document(page_content=document.page_content, metadata=metadata))
    return sanitized


def add_documents_to_store_in_batches(
    store: Any,
    documents: list[Document],
    *,
    ids: list[str],
    batch_size: int = DEFAULT_VECTORSTORE_WRITE_BATCH_SIZE,
) -> None:
    safe_batch_size = max(1, batch_size)
    for start in range(0, len(documents), safe_batch_size):
        end = start + safe_batch_size
        store.add_documents(documents[start:end], ids=ids[start:end])


def reset_local_store(runtime: RetrievalRuntimeSettings) -> None:
    if runtime.vector_backend != 'chroma':
        return

    chroma_path = Path(runtime.chroma_dir)
    if not chroma_path.exists():
        return

    for child in sorted(chroma_path.rglob('*'), reverse=True):
        if child.is_file():
            child.unlink()
        elif child.is_dir():
            child.rmdir()
    chroma_path.rmdir()


def index_documents(documents: list[Document], runtime: RetrievalRuntimeSettings) -> Any:
    store = load_vector_store(runtime)
    ids = _document_ids(documents)
    _delete_existing_documents(store, ids)
    add_documents_to_store_in_batches(store, sanitize_documents_for_vector_store(documents), ids=ids)
    return store


def delete_document_ids(ids: list[str], runtime: RetrievalRuntimeSettings) -> Any:
    store = load_vector_store(runtime)
    _delete_existing_documents(store, ids)
    return store
