from __future__ import annotations

from langchain_core.documents import Document

from .loader import load_image_records
from .runtime import RetrievalRuntimeSettings


def search_image_records(
    query: str,
    runtime: RetrievalRuntimeSettings,
    top_k: int | None = None,
) -> list[Document]:
    del query

    if not runtime.multimodal_enabled:
        return []

    effective_top_k = top_k if top_k is not None else runtime.image_top_k
    if effective_top_k <= 0:
        return []

    records = load_image_records(runtime.image_index_path)
    documents: list[Document] = []
    for record in records[:effective_top_k]:
        page_content = str(
            record.get("page_content")
            or record.get("summary")
            or record.get("caption")
            or ""
        )
        metadata = record.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {
                key: value
                for key, value in record.items()
                if key not in {"page_content", "summary", "caption"}
            }
        metadata = dict(metadata)
        metadata.setdefault("modality", "image")
        documents.append(Document(page_content=page_content, metadata=metadata))

    return documents[:effective_top_k]
