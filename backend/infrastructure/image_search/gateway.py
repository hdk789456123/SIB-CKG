from __future__ import annotations

from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from backend.infrastructure.image_search.native_search import (
    embed_query_image,
    search_image_records_by_embedding,
)


class NativeImageSearchGateway:
    def _runtime_path(self, runtime: Any, attr_name: str, default: str) -> Path:
        project_root = Path(getattr(runtime, "project_root", Path.cwd())).resolve()
        value = Path(getattr(runtime, attr_name, default))
        if value.is_absolute():
            return value
        return (project_root / value).resolve()

    def _search_native_index(self, *, file_path: Path, runtime: Any, top_k: int) -> list[Document]:
        image_index_path = self._runtime_path(runtime, "image_index_path", "data/processed/image_index.jsonl")
        query_embedding = embed_query_image(
            file_path=file_path,
            model_name=str(getattr(runtime, "image_embedding_model", "")),
        )
        return search_image_records_by_embedding(
            query_embedding=query_embedding,
            image_index_path=image_index_path,
            top_k=top_k,
        )

    def search_image(self, *, file_path: Path, runtime: Any, top_k: int) -> list[dict[str, Any]]:
        if not getattr(runtime, "multimodal_enabled", False):
            raise RuntimeError("多模态检索未启用，请设置 MULTIMODAL_ENABLED=true")

        image_index_path = self._runtime_path(runtime, "image_index_path", "data/processed/image_index.jsonl")
        if not image_index_path.exists():
            raise FileNotFoundError("图片索引不存在，请先运行 build_index.py 建立索引")

        docs = self._search_native_index(file_path=file_path, runtime=runtime, top_k=top_k)
        payload: list[dict[str, Any]] = []
        for doc in docs:
            metadata = doc.metadata
            payload.append(
                {
                    "image_path": metadata.get("image_path"),
                    "caption": doc.page_content,
                    "source_name": metadata.get("source_name"),
                    "section_label": metadata.get("section_label"),
                    "figure_id": metadata.get("figure_id"),
                    "figure_group_id": metadata.get("figure_group_id"),
                    "figure_group_caption": metadata.get("figure_group_caption"),
                    "image_label": metadata.get("image_label"),
                    "ocr_text": metadata.get("ocr_text", ""),
                    "vlm_description": metadata.get("vlm_description", ""),
                    "figure_type": metadata.get("figure_type", ""),
                    "vlm_key_values": metadata.get("vlm_key_values", []),
                    "retrieval_score": metadata.get("retrieval_score"),
                }
            )
        return payload

