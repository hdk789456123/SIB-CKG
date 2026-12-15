from __future__ import annotations

import math
from functools import lru_cache

from langchain_core.documents import Document

from backend.infrastructure.diagnostics import report_degradation


@lru_cache(maxsize=4)
def get_cross_encoder(model_name: str, device: str = ""):
    from sentence_transformers import CrossEncoder

    kwargs = {"device": device} if device else {}
    return CrossEncoder(model_name, **kwargs)


def rerank_documents(
    query: str,
    documents: list[Document],
    model_name: str,
    top_k: int,
    *,
    provider: str = "huggingface",
    device: str = "",
) -> list[Document]:
    if not documents:
        return []
    if top_k <= 0:
        return documents

    normalized_provider = provider.strip().lower()
    if normalized_provider in {"", "none"}:
        report_degradation("reranker", "provider_disabled")
        return documents[:top_k]
    if normalized_provider != "huggingface":
        report_degradation("reranker", "unsupported_provider")
        return documents[:top_k]

    try:
        encoder = get_cross_encoder(model_name, device)
        pairs = [(query, doc.page_content[:512]) for doc in documents]
        scores = encoder.predict(pairs)
        if len(scores) != len(documents) or any(not math.isfinite(float(s)) for s in scores):
            raise ValueError("reranker returned an incomplete or nonfinite score vector")
        ranked = sorted(zip(scores, documents, strict=False), key=lambda item: float(item[0]), reverse=True)
    except Exception as error:
        report_degradation("reranker", "prediction_failed", error)
        return documents[:top_k]

    output: list[Document] = []
    for score, doc in ranked[:top_k]:
        metadata = dict(doc.metadata)
        metadata["reranker_score"] = round(float(score), 4)
        output.append(Document(page_content=doc.page_content, metadata=metadata))
    return output


def invalidate_reranker_cache() -> None:
    get_cross_encoder.cache_clear()
