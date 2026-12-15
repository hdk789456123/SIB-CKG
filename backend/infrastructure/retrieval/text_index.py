from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from langchain_core.documents import Document

from .loader import load_chunk_documents
from .runtime import RetrievalRuntimeSettings
from .tokenization import tokenize

_INDEX_CACHE: dict[tuple[Path, float, float, float], _BM25Index] = {}


def _tokenize(text: str) -> list[str]:
    """Domain tokenizer: Chinese bigrams + canonical formula tokens (see tokenization.py)."""
    return tokenize(text)


@dataclass(slots=True)
class _ScoredDocument:
    document: Document
    score: float


class _BM25Index:
    def __init__(self, documents: list[Document], *, k1: float, b: float) -> None:
        self._documents = documents
        self._k1 = k1
        self._b = b
        self._tokenized_documents = [_tokenize(document.page_content) for document in documents]
        self._doc_lengths = [len(tokens) for tokens in self._tokenized_documents]
        # Precomputed once; the old code recounted every document on every query.
        self._term_counts = [Counter(tokens) for tokens in self._tokenized_documents]
        self._avg_doc_length = sum(self._doc_lengths) / max(len(self._doc_lengths), 1)
        self._doc_frequencies: dict[str, int] = {}

        for tokens in self._tokenized_documents:
            for token in set(tokens):
                self._doc_frequencies[token] = self._doc_frequencies.get(token, 0) + 1

    def _idf(self, term: str) -> float:
        doc_count = len(self._documents)
        frequency = self._doc_frequencies.get(term, 0)
        return math.log(1 + (doc_count - frequency + 0.5) / (frequency + 0.5))

    def search(self, query: str, *, top_k: int) -> list[Document]:
        query_terms = _tokenize(query)
        if not query_terms or top_k <= 0:
            return []

        scored_documents: list[_ScoredDocument] = []
        for document, term_counts, doc_length in zip(
            self._documents,
            self._term_counts,
            self._doc_lengths,
            strict=False,
        ):
            score = 0.0
            for term in query_terms:
                term_frequency = term_counts.get(term, 0)
                if term_frequency == 0:
                    continue
                numerator = term_frequency * (self._k1 + 1)
                denominator = term_frequency + self._k1 * (
                    1 - self._b + self._b * doc_length / max(self._avg_doc_length, 1e-9)
                )
                score += self._idf(term) * numerator / denominator

            if score > 0:
                scored_documents.append(_ScoredDocument(document=document, score=score))

        scored_documents.sort(key=lambda item: item.score, reverse=True)
        return [item.document for item in scored_documents[:top_k]]


def _chunk_index_key(runtime: RetrievalRuntimeSettings) -> tuple[Path, float, float, float] | None:
    chunk_path = (runtime.processed_dir / "chunk_preview.jsonl").resolve()
    if not chunk_path.exists():
        return None
    return chunk_path, chunk_path.stat().st_mtime, runtime.bm25_k1, runtime.bm25_b


def _bm25_index(runtime: RetrievalRuntimeSettings) -> _BM25Index | None:
    key = _chunk_index_key(runtime)
    if key is None:
        return None

    cached = _INDEX_CACHE.get(key)
    if cached is not None:
        return cached

    chunk_path = key[0]
    index = _BM25Index(
        load_chunk_documents(chunk_path),
        k1=runtime.bm25_k1,
        b=runtime.bm25_b,
    )
    _INDEX_CACHE[key] = index
    return index


def search_chunk_candidates(
    query: str,
    runtime: RetrievalRuntimeSettings,
    *,
    top_k: int,
) -> list[Document]:
    index = _bm25_index(runtime)
    if index is None:
        return []
    effective_top_k = max(top_k, runtime.top_k)
    return index.search(query, top_k=effective_top_k)
