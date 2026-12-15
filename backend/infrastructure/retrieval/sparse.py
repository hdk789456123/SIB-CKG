"""bge-m3 learned sparse (lexical-weight) retrieval (plan v2, R4).

bge-m3 emits, besides its dense vector, a weight per vocabulary token. Unlike BM25 these
weights are learned, handle Chinese and English in one space and need no tokenizer
hand-tuning. Scoring is the dot product of query and chunk weights.

Opt-in with ``BGE_SPARSE_ENABLED=1``: it adds a third ranking to the RRF fusion in
``hybrid.py``. The index is built once from ``chunk_preview.jsonl`` (``scripts/build_sparse_index.py``,
needs the bge-m3 weights, ~2 GB) and stored as JSON lines next to it; queries only encode the
query text. The encoder is injected so tests never load the model.
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from langchain_core.documents import Document

from .loader import load_chunk_documents
from .runtime import RetrievalRuntimeSettings

INDEX_FILE = "sparse_index.jsonl"
DEFAULT_MODEL = "BAAI/bge-m3"


class SparseEncoder(Protocol):
    def encode(self, texts: Sequence[str]) -> list[dict[str, float]]: ...


class BGEM3SparseEncoder:
    """Lazy wrapper around ``FlagEmbedding.BGEM3FlagModel`` (sparse output only)."""

    def __init__(self, model_name: str = DEFAULT_MODEL, *, batch_size: int = 16, max_length: int = 1024) -> None:
        self._model_name = model_name
        self._batch_size = batch_size
        self._max_length = max_length
        self._model = None

    def encode(self, texts: Sequence[str]) -> list[dict[str, float]]:
        if self._model is None:
            from FlagEmbedding import BGEM3FlagModel

            self._model = BGEM3FlagModel(self._model_name, use_fp16=False)
        output = self._model.encode(
            list(texts),
            batch_size=self._batch_size,
            max_length=self._max_length,
            return_dense=False,
            return_sparse=True,
            return_colbert_vecs=False,
        )
        return [{str(token): float(weight) for token, weight in row.items()} for row in output["lexical_weights"]]


def sparse_enabled(runtime: RetrievalRuntimeSettings | None = None) -> bool:
    """Use the resolved settings snapshot; no-argument legacy callers retain their flag."""
    if runtime is not None and hasattr(runtime, "bge_sparse_enabled"):
        return runtime.bge_sparse_enabled
    return os.environ.get("BGE_SPARSE_ENABLED") == "1"


def score_sparse(query: dict[str, float], document: dict[str, float]) -> float:
    if len(query) > len(document):
        query, document = document, query
    return sum(weight * document[token] for token, weight in query.items() if token in document)


class SparseIndex:
    def __init__(self, documents: list[Document], vectors: list[dict[str, float]], encoder: SparseEncoder) -> None:
        if len(documents) != len(vectors):
            raise ValueError("documents and sparse vectors are out of sync; rebuild the sparse index")
        self._documents = documents
        self._vectors = vectors
        self._encoder = encoder

    def search(self, query: str, *, top_k: int) -> list[Document]:
        if not query.strip() or top_k <= 0:
            return []
        query_vector = self._encoder.encode([query])[0]
        scored = [(score_sparse(query_vector, vector), index) for index, vector in enumerate(self._vectors)]
        scored = [item for item in scored if item[0] > 0]
        scored.sort(key=lambda item: item[0], reverse=True)
        return [self._documents[index] for _, index in scored[:top_k]]


def build_sparse_index_file(
    documents: list[Document], encoder: SparseEncoder, path: Path, *, batch_size: int = 32
) -> int:
    """Encode every chunk and write one JSON line per chunk, in chunk order (resumable by rerun)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        for start in range(0, len(documents), batch_size):
            batch = documents[start : start + batch_size]
            for vector in encoder.encode([document.page_content for document in batch]):
                handle.write(json.dumps(vector, ensure_ascii=False) + "\n")
    temporary.replace(path)
    return len(documents)


def load_sparse_vectors(path: Path) -> list[dict[str, float]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


_INDEX_CACHE: dict[tuple, SparseIndex] = {}


@lru_cache(maxsize=4)
def _get_encoder(model_name: str = DEFAULT_MODEL) -> SparseEncoder:
    return BGEM3SparseEncoder(model_name)


def search_sparse_candidates(
    query: str,
    runtime: RetrievalRuntimeSettings,
    *,
    top_k: int,
    encoder: SparseEncoder | None = None,
) -> list[Document]:
    """Empty when the index file is missing or stale: callers fall back to dense + BM25."""
    if getattr(runtime, "bound_hybrid_index_dir", None) is not None:
        from backend.infrastructure.retrieval.bound_index_store import runtime_index
        return runtime_index(runtime).search(query, top_k=top_k, channel="sparse")
    chunk_path = (runtime.processed_dir / "chunk_preview.jsonl").resolve()
    index_path = runtime.processed_dir / INDEX_FILE
    if not chunk_path.exists() or not index_path.exists():
        return []
    model_name = getattr(runtime, "bge_sparse_model", DEFAULT_MODEL)
    # An index caches its encoder as well as its vectors; do not reuse a previous
    # experiment's encoder when the selected local model or injected encoder changes.
    key = (index_path.resolve(), index_path.stat().st_mtime_ns, chunk_path.stat().st_mtime_ns,
           model_name, id(encoder) if encoder is not None else None)
    index = _INDEX_CACHE.get(key)
    if index is None:
        documents = load_chunk_documents(chunk_path)
        try:
            index = SparseIndex(documents, load_sparse_vectors(index_path), encoder or _get_encoder(model_name))
        except ValueError:
            return []  # chunk file changed since the index was built
        _INDEX_CACHE[key] = index
    return index.search(query, top_k=top_k)
