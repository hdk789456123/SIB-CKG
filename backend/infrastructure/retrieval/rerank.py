from __future__ import annotations

from functools import lru_cache

from langchain_core.documents import Document


@lru_cache(maxsize=2)
def get_cross_encoder(model_name: str):
    from sentence_transformers import CrossEncoder

    return CrossEncoder(model_name)


def rerank_documents(
    query: str,
    documents: list[Document],
    model_name: str,
    top_k: int,
    *,
    provider: str = "huggingface",
) -> list[Document]:
    if not documents:
        return []
    if top_k <= 0:
        return documents

    normalized_provider = provider.strip().lower()
    if normalized_provider in {"", "none"}:
        return documents[:top_k]
    if normalized_provider != "huggingface":
        return documents[:top_k]

    try:
        encoder = get_cross_encoder(model_name)
        pairs = [(query, doc.page_content[:512]) for doc in documents]
        scores = encoder.predict(pairs)
        ranked = sorted(zip(scores, documents, strict=False), key=lambda item: float(item[0]), reverse=True)
    except Exception:
        return documents[:top_k]

    output: list[Document] = []
    for score, doc in ranked[:top_k]:
        metadata = dict(doc.metadata)
        metadata["reranker_score"] = round(float(score), 4)
        output.append(Document(page_content=doc.page_content, metadata=metadata))
    return output


def invalidate_reranker_cache() -> None:
    get_cross_encoder.cache_clear()
