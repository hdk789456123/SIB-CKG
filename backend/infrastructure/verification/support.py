from __future__ import annotations

import re
from typing import Any

from backend.domain.trust import TrustReport

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9\-\+\.]+")

_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "are",
        "was",
        "were",
        "has",
        "have",
        "had",
        "not",
        "but",
        "with",
        "this",
        "that",
        "from",
        "its",
        "their",
        "been",
        "can",
        "which",
        "also",
        "more",
        "than",
        "into",
        "about",
        "used",
        "using",
        "based",
        "show",
        "shows",
        "showed",
        "shown",
        "high",
        "low",
        "good",
        "well",
        "such",
        "when",
        "where",
        "after",
        "two",
        "one",
        "all",
        "new",
        "via",
        "due",
        "per",
        "each",
        "both",
    }
)


def _tokenize(text: str) -> set[str]:
    return {
        token.lower()
        for token in TOKEN_PATTERN.findall(text)
        if len(token) > 2 and token.lower() not in _STOPWORDS
    }


def _keyword_overlap(answer: str, documents: list[Any]) -> tuple[float, int]:
    answer_terms = _tokenize(answer)
    context_terms: set[str] = set()
    sources: set[str] = set()

    for document in documents:
        context_terms.update(_tokenize(getattr(document, "page_content", "")))
        metadata = getattr(document, "metadata", {}) or {}
        source_name = metadata.get("source_name")
        if source_name:
            sources.add(str(source_name))

    if not answer_terms or not context_terms:
        return 0.0, len(sources)

    common = answer_terms & context_terms
    precision = len(common) / len(answer_terms)
    recall = len(common) / len(context_terms)
    overlap = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return overlap, len(sources)


def keyword_support_report(answer: str, documents: list[Any]) -> TrustReport:
    if not documents:
        return TrustReport(
            answer_supported=False,
            evidence_overlap=0.0,
            unique_sources=0,
            recommendation="No evidence retrieved. Do not trust the answer.",
            confidence=0.0,
            judge_mode="keyword",
            claim_verdicts=[],
        )

    overlap, unique_sources = _keyword_overlap(answer, documents)
    answer_supported = overlap >= 0.15 and unique_sources >= 1

    recommendation = (
        "Answer appears grounded in retrieved evidence."
        if answer_supported
        else "Evidence is weak. Consider reviewing citations or switching to hybrid retrieval."
    )
    overlap_score = round(overlap, 4)
    return TrustReport(
        answer_supported=answer_supported,
        evidence_overlap=overlap_score,
        unique_sources=unique_sources,
        recommendation=recommendation,
        confidence=overlap_score,
        judge_mode="keyword",
        claim_verdicts=[],
    )
