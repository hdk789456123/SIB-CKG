from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

ChunkCacheKey = tuple[Path, float]
ImageCacheKey = tuple[Path, float]

_CHUNK_CACHE: dict[ChunkCacheKey, list[Document]] = {}
_IMAGE_CACHE: dict[ImageCacheKey, list[dict[str, Any]]] = {}


def _mtime_key(path: Path) -> tuple[Path, float] | None:
    if not path.exists():
        return None
    return path.resolve(), path.stat().st_mtime


def load_chunk_documents(path: Path) -> list[Document]:
    key = _mtime_key(path)
    if key is None:
        return []
    cached = _CHUNK_CACHE.get(key)
    if cached is not None:
        return list(cached)

    documents: list[Document] = []
    with path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(payload, dict):
                continue

            page_content = payload.get("page_content")
            metadata = payload.get("metadata")
            if not isinstance(page_content, str) or not page_content:
                continue
            if not isinstance(metadata, dict):
                continue

            documents.append(Document(page_content=page_content, metadata=dict(metadata)))

    _CHUNK_CACHE.clear()
    _CHUNK_CACHE[key] = documents
    return list(documents)


def load_image_records(path: Path) -> list[dict[str, Any]]:
    key = _mtime_key(path)
    if key is None:
        return []
    cached = _IMAGE_CACHE.get(key)
    if cached is not None:
        return list(cached)

    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                records.append(dict(payload))

    _IMAGE_CACHE.clear()
    _IMAGE_CACHE[key] = records
    return list(records)
