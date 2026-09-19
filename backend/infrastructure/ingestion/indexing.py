from __future__ import annotations

import hashlib
import json
import traceback
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from backend.config.settings import AppSettings
from backend.infrastructure.image_search.native_search import ImageEncoder
from backend.infrastructure.ingestion.chunking import apply_contextual_prefix, split_documents
from backend.infrastructure.ingestion.cleaning import clean_documents
from backend.infrastructure.ingestion.extraction import enrich_documents
from backend.infrastructure.ingestion.loaders import list_source_files, load_file
from backend.infrastructure.ingestion.source_metadata import resolve_source_display_metadata
from backend.infrastructure.ingestion.vision_enrichment import (
    describe_image_vlm,
    ocr_image,
    postprocess_ocr_text,
)


def _md5_file(path: Path, chunk_size: int = 65536) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class SourceRegistryEntry:
    file_hash: str
    chunk_ids: list[str] = field(default_factory=list)
    source_kind: str = "md"


@dataclass(frozen=True, slots=True)
class SourceChangeSet:
    changed: list[Path]
    deleted: list[Path]
    updated_hashes: dict[str, str]
    stale_chunk_ids: list[str]


@dataclass(frozen=True, slots=True)
class CorpusPreparationResult:
    chunks: list[Document]
    extraction_rows: list[dict[str, Any]]
    failed_files: list[Path]


def _source_key(path: Path) -> str:
    return str(path.resolve())


def load_source_registry(registry_path: Path) -> dict[str, SourceRegistryEntry]:
    if not registry_path.exists():
        return {}

    registry: dict[str, SourceRegistryEntry] = {}
    with registry_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                path = str(record["path"])
                file_hash = str(record.get("hash") or record.get("md5") or "")
                if not file_hash:
                    continue
                raw_chunk_ids = record.get("chunk_ids", [])
                chunk_ids = [str(item) for item in raw_chunk_ids] if isinstance(raw_chunk_ids, list) else []
                source_kind = str(record.get("source_kind") or "md")
                registry[path] = SourceRegistryEntry(
                    file_hash=file_hash,
                    chunk_ids=chunk_ids,
                    source_kind=source_kind,
                )
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                continue
    return registry


def save_source_registry(registry: dict[str, SourceRegistryEntry], registry_path: Path) -> None:
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    with registry_path.open("w", encoding="utf-8") as handle:
        for path_str, entry in sorted(registry.items()):
            handle.write(
                json.dumps(
                    {
                        "path": path_str,
                        "hash": entry.file_hash,
                        "chunk_ids": entry.chunk_ids,
                        "source_kind": entry.source_kind,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )


def compute_source_changes(
    file_paths: list[Path],
    registry: dict[str, SourceRegistryEntry],
) -> SourceChangeSet:
    changed: list[Path] = []
    updated_hashes: dict[str, str] = {}
    current_keys: set[str] = set()
    stale_chunk_ids: list[str] = []

    for path in file_paths:
        key = _source_key(path)
        current_keys.add(key)
        file_hash = _md5_file(path)
        updated_hashes[key] = file_hash
        old_entry = registry.get(key)
        if old_entry is None or old_entry.file_hash != file_hash:
            changed.append(path)
            if old_entry is not None:
                stale_chunk_ids.extend(old_entry.chunk_ids)

    deleted: list[Path] = []
    for key, entry in sorted(registry.items()):
        if key not in current_keys:
            deleted.append(Path(key))
            stale_chunk_ids.extend(entry.chunk_ids)

    return SourceChangeSet(
        changed=changed,
        deleted=deleted,
        updated_hashes=updated_hashes,
        stale_chunk_ids=stale_chunk_ids,
    )


def collect_chunk_ids_by_source(documents: Iterable[Document]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for document in documents:
        source = document.metadata.get("source")
        chunk_id = document.metadata.get("chunk_id")
        if not isinstance(source, str) or not isinstance(chunk_id, str):
            continue
        grouped.setdefault(str(Path(source).resolve()), []).append(chunk_id)
    return grouped


def stale_chunk_ids_for_paths(
    registry: dict[str, SourceRegistryEntry],
    paths: Iterable[Path],
) -> list[str]:
    stale_ids: list[str] = []
    for path in paths:
        entry = registry.get(_source_key(path))
        if entry is not None:
            stale_ids.extend(entry.chunk_ids)
    return stale_ids


def _source_kind_for_path(path: Path) -> str:
    key = str(path.resolve())
    suffix = path.suffix.lower().lstrip(".") or "md"
    return "mineru_md" if "/mineru/" in key else suffix


def merge_source_registry(
    *,
    previous: dict[str, SourceRegistryEntry],
    all_paths: list[Path],
    updated_hashes: dict[str, str],
    changed_paths: list[Path],
    chunk_ids_by_source: dict[str, list[str]],
) -> dict[str, SourceRegistryEntry]:
    changed_keys = {_source_key(path) for path in changed_paths}
    current_keys = {_source_key(path) for path in all_paths}
    merged: dict[str, SourceRegistryEntry] = {}
    for key in sorted(current_keys):
        path = Path(key)
        if key in changed_keys:
            merged[key] = SourceRegistryEntry(
                file_hash=updated_hashes[key],
                chunk_ids=chunk_ids_by_source.get(key, []),
                source_kind=_source_kind_for_path(path),
            )
        elif key in previous:
            merged[key] = previous[key]
        else:
            merged[key] = SourceRegistryEntry(
                file_hash=updated_hashes[key],
                chunk_ids=[],
                source_kind=_source_kind_for_path(path),
            )
    return merged


def build_source_registry_for_paths(
    paths: list[Path],
    chunk_ids_by_source: dict[str, list[str]],
) -> dict[str, SourceRegistryEntry]:
    registry: dict[str, SourceRegistryEntry] = {}
    for path in paths:
        key = _source_key(path)
        registry[key] = SourceRegistryEntry(
            file_hash=_md5_file(path),
            chunk_ids=chunk_ids_by_source.get(key, []),
            source_kind=_source_kind_for_path(path),
        )
    return registry


def load_registry(registry_path: Path) -> dict[str, str]:
    return {path: entry.file_hash for path, entry in load_source_registry(registry_path).items()}


def save_registry(registry: dict[str, str], registry_path: Path) -> None:
    save_source_registry(
        {path: SourceRegistryEntry(file_hash=file_hash) for path, file_hash in registry.items()},
        registry_path,
    )


def compute_changed_files(file_paths: list[Path], registry: dict[str, str]) -> tuple[list[Path], dict[str, str]]:
    source_registry = {
        path: SourceRegistryEntry(file_hash=file_hash) for path, file_hash in registry.items()
    }
    changes = compute_source_changes(file_paths, source_registry)
    return changes.changed, changes.updated_hashes


def write_jsonl(records: list[dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_chunk_preview(documents: list[Document], output_path: Path) -> None:
    payload = [
        {
            "page_content": document.page_content,
            "metadata": document.metadata,
        }
        for document in documents
    ]
    write_jsonl(payload, output_path)


def _resolve_processed_dir(settings: AppSettings | Any, source_dir: Path) -> Path:
    raw_value = getattr(settings, "processed_dir", None)
    if raw_value is None:
        return source_dir.parent / "processed"
    processed_dir = Path(raw_value)
    if processed_dir.is_absolute():
        return processed_dir
    project_root = Path(getattr(settings, "project_root", Path.cwd()))
    return project_root / processed_dir


def _apply_source_display_metadata(
    documents: list[Document],
    source_path: Path,
    *,
    source_dir: Path,
    processed_dir: Path,
) -> list[Document]:
    display_metadata = resolve_source_display_metadata(
        source_path,
        source_dir=source_dir,
        processed_dir=processed_dir,
    )
    for document in documents:
        document.metadata.update(display_metadata)
    return documents


def prepare_corpus(
    settings: AppSettings | Any,
    *,
    source_dir: Path,
    file_filter: set[Path] | None = None,
    source_paths: list[Path] | None = None,
) -> tuple[list[Document], list[dict[str, Any]]]:
    result = prepare_corpus_with_failures(
        settings,
        source_dir=source_dir,
        file_filter=file_filter,
        source_paths=source_paths,
    )
    return result.chunks, result.extraction_rows


def prepare_corpus_with_failures(
    settings: AppSettings | Any,
    *,
    source_dir: Path,
    file_filter: set[Path] | None = None,
    source_paths: list[Path] | None = None,
) -> CorpusPreparationResult:
    all_paths = sorted(source_paths) if source_paths is not None else list_source_files(source_dir)
    selected_paths = all_paths
    if file_filter is not None:
        allowed = {item.resolve() for item in file_filter}
        selected_paths = [path for path in all_paths if path.resolve() in allowed]

    processed_dir = _resolve_processed_dir(settings, source_dir)
    raw_documents: list[Document] = []
    failed_files: list[Path] = []
    for path in selected_paths:
        try:
            documents = load_file(path)
            raw_documents.extend(
                _apply_source_display_metadata(
                    documents,
                    path,
                    source_dir=source_dir,
                    processed_dir=processed_dir,
                )
            )
        except Exception as exc:  # pragma: no cover - parity with legacy indexing UX
            failed_files.append(path)
            print(f"  ⚠ 跳过文件（解析失败）: {path.name}")
            print(f"    原因: {exc}")
            traceback.print_exc()

    if failed_files:  # pragma: no cover - exercised only on parser failure
        print(f"\n  共跳过 {len(failed_files)} 个文件：{', '.join(str(path) for path in failed_files)}")

    cleaned = clean_documents(raw_documents)
    chunks = split_documents(
        cleaned,
        chunk_size=int(getattr(settings, "chunk_size", 900)),
        chunk_overlap=int(getattr(settings, "chunk_overlap", 150)),
    )
    enriched_chunks, extraction_rows = enrich_documents(chunks)
    if bool(getattr(settings, "contextual_chunking_enabled", True)):
        enriched_chunks = apply_contextual_prefix(enriched_chunks, settings=settings, use_llm=False)
    return CorpusPreparationResult(
        chunks=enriched_chunks,
        extraction_rows=extraction_rows,
        failed_files=failed_files,
    )


def build_image_index(documents: list[Document], settings: AppSettings | Any) -> list[dict[str, Any]]:
    if not bool(getattr(settings, "multimodal_enabled", True)):
        return []

    image_model = str(getattr(settings, "resolve_embedding_image_model", lambda: getattr(settings, "image_embedding_model", ""))())
    if not image_model:
        return []

    encoder = ImageEncoder(image_model)
    seen_records: set[tuple[str, str | None, str | None, str | None, str]] = set()
    records: list[dict[str, Any]] = []

    for document in documents:
        image_path = document.metadata.get("image_path")
        if not image_path:
            continue
        image_path_str = str(image_path)
        unique_key = (
            image_path_str,
            document.metadata.get("panel_id"),
            document.metadata.get("figure_id"),
            document.metadata.get("image_label"),
            document.page_content,
        )
        if unique_key in seen_records:
            continue
        image_file = Path(image_path_str)
        if not image_file.exists():
            continue

        seen_records.add(unique_key)
        embedding = encoder.encode_image(image_file)
        caption = document.page_content
        vlm_description = ""
        figure_type = ""
        ocr_text = ""
        vlm_key_values: list[dict[str, str]] = []
        if bool(getattr(settings, "vlm_enabled", False)):
            ocr_text = postprocess_ocr_text(ocr_image(image_file))
            if ocr_text:
                caption = f"{caption} {ocr_text}".strip()

            vlm_result = describe_image_vlm(image_file, settings, caption=document.page_content)
            if isinstance(vlm_result, dict):
                vlm_description = str(vlm_result.get("description", ""))
                figure_type = str(vlm_result.get("figure_type", ""))
                raw_key_values = vlm_result.get("key_values", [])
                if isinstance(raw_key_values, list):
                    vlm_key_values = [item for item in raw_key_values if isinstance(item, dict)]
                if vlm_description:
                    caption = f"{caption} {vlm_description}".strip()
        records.append(
            {
                "image_path": image_path_str,
                "caption": caption,
                "ocr_text": ocr_text,
                "vlm_description": vlm_description,
                "figure_type": figure_type,
                "vlm_key_values": vlm_key_values,
                "source": document.metadata.get("source"),
                "source_name": document.metadata.get("source_name"),
                "section_label": document.metadata.get("section_label") or document.metadata.get("section"),
                "figure_id": document.metadata.get("figure_id"),
                "parent_figure_id": document.metadata.get("parent_figure_id") or document.metadata.get("figure_id"),
                "figure_group_id": document.metadata.get("figure_group_id"),
                "figure_group_caption": document.metadata.get("figure_group_caption"),
                "panel_label": document.metadata.get("panel_label"),
                "panel_id": document.metadata.get("panel_id"),
                "image_label": document.metadata.get("image_label"),
                "previous_context": document.metadata.get("previous_context"),
                "next_context": document.metadata.get("next_context"),
                "embedding": embedding,
            }
        )

    image_index_path = Path(settings.image_index_path)
    project_root = Path(getattr(settings, "project_root", Path.cwd()))
    if not image_index_path.is_absolute():
        image_index_path = project_root / image_index_path
    if records:
        write_jsonl(records, image_index_path)
    return records
