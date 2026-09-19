from __future__ import annotations

from backend.workflows.research.contracts import CRAGContext


def decide_crag(*, confidence: float | None, high: float, low: float, refined_docs_count: int = 0) -> CRAGContext:
    score = float(confidence or 0.0)
    if score >= high:
        return CRAGContext(decision="correct", refined_docs_count=refined_docs_count)
    if score >= low:
        return CRAGContext(decision="ambiguous", refined_docs_count=refined_docs_count)
    return CRAGContext(decision="incorrect", refined_docs_count=refined_docs_count)
