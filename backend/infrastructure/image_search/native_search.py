from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, cast

import numpy as np
from langchain_core.documents import Document

from backend.infrastructure.retrieval.loader import load_image_records


def _cosine_similarity(left: np.ndarray, right: np.ndarray) -> float:
    left_norm = np.linalg.norm(left)
    right_norm = np.linalg.norm(right)
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return float(np.dot(left, right) / (left_norm * right_norm))


def _normalize_feature_vector(features: np.ndarray) -> list[float]:
    vector = np.asarray(features, dtype=np.float32).squeeze()
    if vector.ndim != 1:
        vector = vector.reshape(-1)
    vector_norm = np.linalg.norm(vector)
    if vector_norm > 0:
        vector = vector / (vector_norm + 1e-12)
    return vector.astype(np.float32).tolist()


def _feature_output_to_array(features: Any) -> np.ndarray:
    pooler_output = getattr(features, "pooler_output", None)
    tensor = pooler_output if pooler_output is not None else features
    return tensor.cpu().numpy()


def _is_chinese_clip(model_name: str) -> bool:
    normalized = model_name.lower()
    return "chinese-clip" in normalized or "chinese_clip" in normalized


class ImageEncoder:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._processor: Any | None = None
        self._model: Any | None = None
        self._torch: Any | None = None

    def _lazy_init(self) -> None:
        if self._processor is not None and self._model is not None and self._torch is not None:
            return

        try:
            import torch
            from PIL import Image  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "Multimodal image retrieval requires torch, Pillow, and transformers."
            ) from exc

        self._torch = torch
        if _is_chinese_clip(self.model_name):
            try:
                from transformers import ChineseCLIPModel, ChineseCLIPProcessor
            except ImportError as exc:
                raise RuntimeError(
                    "Multimodal image retrieval requires torch, Pillow, and transformers."
                ) from exc
            self._processor = ChineseCLIPProcessor.from_pretrained(self.model_name)
            self._model = ChineseCLIPModel.from_pretrained(self.model_name)
        else:
            try:
                from transformers import CLIPModel, CLIPProcessor
            except ImportError as exc:
                raise RuntimeError(
                    "Multimodal image retrieval requires torch, Pillow, and transformers."
                ) from exc
            self._processor = CLIPProcessor.from_pretrained(self.model_name)
            self._model = CLIPModel.from_pretrained(self.model_name)
        self._model.eval()

    def encode_image(self, image_path: Path) -> list[float]:
        self._lazy_init()
        from PIL import Image

        processor = cast(Any, self._processor)
        model = cast(Any, self._model)
        torch_module = cast(Any, self._torch)
        image = Image.open(image_path).convert("RGB")
        inputs = processor(images=image, return_tensors="pt")
        with torch_module.no_grad():
            features = model.get_image_features(**inputs)
        return _normalize_feature_vector(_feature_output_to_array(features))


@lru_cache(maxsize=2)
def _get_image_encoder(model_name: str) -> ImageEncoder:
    return ImageEncoder(model_name)


def embed_query_image(*, file_path: Path, model_name: str) -> list[float]:
    encoder = _get_image_encoder(model_name)
    return encoder.encode_image(file_path)


def _record_to_document(*, score: float, record: dict[str, Any]) -> Document:
    return Document(
        page_content=str(record.get("caption", "")),
        metadata={
            "modality": "image",
            "image_path": record.get("image_path"),
            "source": record.get("source"),
            "source_name": record.get("source_name"),
            "section_label": record.get("section_label"),
            "figure_id": record.get("figure_id"),
            "parent_figure_id": record.get("parent_figure_id"),
            "figure_group_id": record.get("figure_group_id"),
            "evidence_group_id": record.get("figure_group_id"),
            "figure_group_caption": record.get("figure_group_caption"),
            "panel_label": record.get("panel_label"),
            "panel_id": record.get("panel_id"),
            "image_label": record.get("image_label"),
            "ocr_text": record.get("ocr_text", ""),
            "vlm_description": record.get("vlm_description", ""),
            "figure_type": record.get("figure_type", ""),
            "vlm_key_values": record.get("vlm_key_values", []),
            "retrieval_score": round(score, 4),
        },
    )


def search_image_records_by_embedding(
    *,
    query_embedding: list[float],
    image_index_path: Path,
    top_k: int,
) -> list[Document]:
    if top_k <= 0 or not image_index_path.exists():
        return []

    records = load_image_records(image_index_path)
    if not records:
        return []

    query_vector = np.array(query_embedding, dtype=np.float32)
    scored: list[tuple[float, dict[str, Any]]] = []
    for record in records:
        embedding = record.get("embedding")
        if not isinstance(embedding, list) or not embedding:
            continue
        try:
            score = _cosine_similarity(query_vector, np.array(embedding, dtype=np.float32))
        except (TypeError, ValueError):
            continue
        scored.append((score, record))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        _record_to_document(score=score, record=record)
        for score, record in scored[:top_k]
    ]
