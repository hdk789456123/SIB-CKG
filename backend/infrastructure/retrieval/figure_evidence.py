"""Opt-in, CPU-only lexical retrieval of existing FigureRecord JSONL sidecars.

This adapter does not call a visual model, build a dense/BM25 corpus index, write a
knowledge graph, or convert visual observations into measurements. Model confidence
is retained separately; unvalidated generated readouts always have effective low
reading confidence and are excluded from numeric training.
Search checks the current local image bytes against the recorded hash before
returning a candidate; this integrity check does not validate the model's reading.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import stat
from collections import Counter
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from pydantic import ValidationError

from backend.infrastructure.ingestion.llm_extraction.figures import FigureRecord
from backend.infrastructure.retrieval.tokenization import tokenize

_LOGGER = logging.getLogger(__name__)
_SHA256 = re.compile(r"[0-9a-f]{64}", re.IGNORECASE)


def figure_record_to_document(
    record: FigureRecord, *, source: Path, publication: Mapping[str, Any] | None = None,
) -> Document:
    """Keep original caption provenance distinct from generated visual readouts."""
    if not all(value.strip() for value in (
        record.paper_id, record.figure_id, record.image_path, record.model, record.prompt_version,
    )) or _SHA256.fullmatch(record.image_sha256) is None:
        raise ValueError("figure evidence requires paper, image hash/path, figure, model and prompt provenance")
    publication = publication or {}
    title = str(publication.get("title") or record.paper_id)
    identity = [record.paper_id, record.figure_id, record.image_sha256.lower(),
                record.model, record.prompt_version]
    chunk_id = "figure-description-" + hashlib.sha256(
        json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:24]
    description = record.to_text()
    content = (
        f"图像证据: {record.figure_id} [paper_id={record.paper_id}]\n"
        "modality=figure; reading_confidence=low\n"
        f"图注原文: {record.caption or '（无图注）'}\n"
        f"模型读图描述（未人工验证）:\n{description}\n"
        "使用边界: 图中观察不可作为数值测量或训练样本。\n"
        f"文献: {title}"
    )
    return Document(page_content=content, metadata={
        "source": str(source), "source_name": title, "title": title,
        "paper_id": record.paper_id, "chunk_id": chunk_id,
        "modality": "figure", "evidence_modality": "figure",
        "figure_id": record.figure_id, "figure_group_id": record.figure_id.split("#", 1)[0],
        "figure_group_caption": record.caption, "image_path": record.image_path,
        "image_sha256": record.image_sha256.lower(), "figure_type": record.description.figure_type,
        "model": record.model, "prompt_version": record.prompt_version,
        "reading_confidence": "low",
        "model_reading_confidence": record.description.reading_confidence,
        "visual_validation_status": "unvalidated",
        "image_integrity_status": "not_checked",
        "measurement_eligible": False, "numeric_training_allowed": False, "numeric_use_allowed": False,
        "evidence_quote": record.caption, "generated_description": description,
        "retrieval_channel": "figure_description_lexical",
        "doi": publication.get("doi"), "year": publication.get("year"),
    })


def _file_identity(value: os.stat_result) -> tuple[int, ...]:
    return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns


@lru_cache(maxsize=2)
def _load_documents(path: str, stamp: tuple[int, ...]) -> tuple[Document, ...]:
    del stamp  # Inode and ctime supplement size/mtime in the sidecar cache key.
    documents: dict[tuple[str, ...], tuple[str, Document]] = {}
    conflicts: set[tuple[str, ...]] = set()
    for line_number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = FigureRecord.model_validate(json.loads(line))
            document = figure_record_to_document(record, source=Path(path))
        except (ValueError, TypeError, ValidationError):
            _LOGGER.warning("Skipping invalid figure evidence row %s:%s", path, line_number)
            continue
        identity = (record.paper_id, record.figure_id, record.model, record.prompt_version)
        fingerprint = hashlib.sha256(json.dumps(
            record.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        document.metadata.update(source_record_sha256=fingerprint, source_line_number=line_number,
                                 claim_support="not_assessed")
        previous = documents.get(identity)
        if previous is not None and previous[0] != fingerprint:
            conflicts.add(identity)
        else:
            documents[identity] = (fingerprint, document)
    if conflicts:
        _LOGGER.warning("Skipping %s conflicting figure identities in %s", len(conflicts), path)
    return tuple(document for identity, (_, document) in documents.items() if identity not in conflicts)


def _verified_image_path(document: Document) -> Path | None:
    """Verify current bytes even on a sidecar cache hit; never cache image validity."""
    image = Path(document.metadata["image_path"])
    if not image.is_absolute():
        image = Path(document.metadata["source"]).parent / image
    try:
        image = image.resolve(strict=True)
        # Nonblocking open plus fstat avoids hanging on a FIFO masquerading as an image.
        descriptor = os.open(image, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(descriptor, "rb") as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode):
                return None
            digest = hashlib.sha256()
            while block := handle.read(64 * 1024):
                digest.update(block)
            after = os.fstat(handle.fileno())
        if _file_identity(before) != _file_identity(after) or _file_identity(after) != _file_identity(image.stat()):
            return None  # the file changed/replaced while being read
        if digest.hexdigest() != document.metadata["image_sha256"]:
            return None
    except (OSError, ValueError):
        return None
    return image


def load_verified_figure_documents(path: Path, *, strict: bool = False) -> list[Document]:
    """Load full records with source hashes and current image integrity.

    Strict mode is intended for immutable index builds: malformed, conflicting,
    duplicate or unavailable rows abort the build instead of silently reducing it.
    """
    resolved = path.resolve(strict=True)
    before = _file_identity(resolved.stat())
    source_hash = hashlib.sha256(resolved.read_bytes()).hexdigest()
    documents = _load_documents(str(resolved), before)
    if strict and len(documents) != sum(bool(line.strip()) for line in resolved.read_text().splitlines()):
        raise ValueError("figure source contains malformed, duplicate or conflicting records")
    output = []
    for document in documents:
        image = _verified_image_path(document)
        if image is None:
            if strict:
                raise ValueError("figure image is missing or has changed")
            continue
        copied = document.model_copy(deep=True)
        copied.metadata.update(source_input_sha256=source_hash, image_path=str(image),
                               image_integrity_status="sha256_verified")
        output.append(copied)
    if before != _file_identity(resolved.stat()) or hashlib.sha256(resolved.read_bytes()).hexdigest() != source_hash:
        raise ValueError("figure source changed while being loaded")
    return output


def search_figure_evidence(
    query: str, path: Path | None, *, top_k: int = 5,
) -> list[Document]:
    """Search an optional full figures.jsonl file without altering any corpus.

    Complete formula queries require the same normalized composition in the figure
    text. This avoids a generic term such as capacity broadening an unknown material.
    Missing, empty or malformed optional sidecars cannot disable normal retrieval.
    Candidates require a current matching local image; invalid images are skipped
    before top_k is filled. Hash verification does not certify model readout accuracy.
    """
    query_terms = set(tokenize(query))
    if path is None or not query_terms or top_k <= 0:
        return []
    try:
        resolved = path.resolve()
        if not resolved.is_file():
            return []
        documents = _load_documents(str(resolved), _file_identity(resolved.stat()))
    except (OSError, UnicodeError):
        _LOGGER.warning("Unable to read optional figure evidence sidecar %s", path, exc_info=True)
        return []
    formulas = {term for term in query_terms if term.startswith("chem:")}
    scored: list[tuple[float, Document]] = []
    for document in documents:
        tokens = Counter(tokenize(
            str(document.metadata["generated_description"]) + " " + str(document.metadata["paper_id"])
        ))
        if formulas and not formulas.intersection(tokens):
            continue
        score = sum(math.log1p(tokens[term]) for term in query_terms if tokens[term])
        if score <= 0:
            continue
        scored.append((score, document))
    scored.sort(key=lambda item: (-item[0], str(item[1].metadata["chunk_id"])))
    results: list[Document] = []
    for score, document in scored:
        image = _verified_image_path(document)
        if image is None:
            _LOGGER.warning("Skipping unavailable or changed figure image %s", document.metadata["image_path"])
            continue
        result = document.model_copy(deep=True)
        result.metadata.update(score=score, image_path=str(image), image_integrity_status="sha256_verified")
        results.append(result)
        if len(results) == top_k:
            break
    return results
