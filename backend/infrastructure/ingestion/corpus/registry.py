"""Corpus registry: the single source of truth for every PDF in the corpus (plan v2, R1).

One entry per unique file content (sha256). Each entry records where copies live, the
paper id, DOI / title, de-duplication verdict, screening label and MinerU parse status.
The registry is updated incrementally: re-running only reads PDFs it has not seen.

De-duplication levels:
1. identical content (sha256)              -> one entry, several ``paths``
2. same DOI (e.g. accepted manuscript + published version) -> ``duplicate_of``
3. near-identical title (similarity >= 0.95, blocked by title prefix / suffix)
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from backend.infrastructure.ingestion.corpus.identifiers import (
    extract_dois,
    normalize_title,
    title_similarity,
)

TITLE_DUPLICATE_THRESHOLD = 0.95
FIRST_TEXT_CHARS = 3000
_LEGACY_ID = re.compile(r"^(P\d{3,4})_")
_BAD_METADATA_TITLE = re.compile(
    r"^(?:microsoft word|untitled|document\d*|\d+[-_.]|1-s2\.0|s\d{5}|pdf|title)", re.IGNORECASE
)


class RegistryEntry(BaseModel):
    paper_id: str = ""
    sha256: str
    file_name: str
    paths: list[str] = Field(default_factory=list)
    size_mb: float = 0.0
    page_count: int | None = None
    doi: str | None = None
    title: str = ""
    title_source: str = ""  # "metadata" | "first_page" | "bibliography"
    first_text: str = ""
    duplicate_of: str | None = None
    duplicate_reason: str = ""
    screen_label: str = ""  # cathode_research | review | off_topic | uncertain
    screen_family: str = ""
    screen_reason: str = ""
    screen_confidence: float | None = None
    screen_source: str = ""
    parse_status: str = ""  # done | failed | queued | ""
    md_path: str = ""
    registered_at: str = ""

    @property
    def is_primary(self) -> bool:
        return self.duplicate_of is None


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def load_registry(path: Path) -> dict[str, RegistryEntry]:
    if not path.exists():
        return {}
    entries: dict[str, RegistryEntry] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entry = RegistryEntry.model_validate_json(line)
            entries[entry.sha256] = entry
    return entries


def save_registry(entries: dict[str, RegistryEntry], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(entries.values(), key=lambda entry: (entry.paper_id or "~", entry.sha256))
    temporary = path.with_suffix(".tmp")
    temporary.write_text("".join(entry.model_dump_json() + "\n" for entry in ordered), encoding="utf-8")
    temporary.replace(path)  # atomic: a crash never leaves a half-written registry


def discover_pdfs(source_dirs: Iterable[Path], exclude_dirs: Iterable[Path] = ()) -> list[Path]:
    excluded = [directory.resolve() for directory in exclude_dirs]
    found: list[Path] = []
    for directory in source_dirs:
        for path in sorted(directory.rglob("*")):
            if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".pdf":
                continue
            resolved = path.resolve()
            if any(resolved.is_relative_to(excluded_dir) for excluded_dir in excluded):
                continue
            found.append(path)
    return found


def _plausible_metadata_title(title: str | None) -> bool:
    if not title:
        return False
    title = title.strip()
    return 20 <= len(title) <= 400 and not _BAD_METADATA_TITLE.match(title)


def _title_from_first_page(text: str) -> str:
    for line in (line.strip() for line in text.splitlines()):
        if 30 <= len(line) <= 300 and not re.search(
            r"journal|volume|doi|www\.|http|received|copyright|©|elsevier|wiley|issn|contents lists",
            line,
            re.IGNORECASE,
        ):
            return line
    return ""


def read_pdf_identity(path: Path) -> dict[str, Any]:
    """Title / DOI / first-page text from the PDF; never raises (broken PDFs get blanks)."""
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # malformed-PDF warnings are noise here
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        metadata = reader.metadata or {}
        metadata_title = str(metadata.get("/Title") or "")
        # Many publishers store the DOI in the document info dictionary.
        metadata_text = " ".join(
            str(metadata.get(key) or "") for key in ("/doi", "/DOI", "/Subject", "/Keywords", "/WPS-ARTICLEDOI")
        )
        text = ""
        for page in reader.pages[:2]:
            text += (page.extract_text() or "") + "\n"
        page_count = len(reader.pages)
    except Exception:  # noqa: BLE001 - corrupt / encrypted PDFs are recorded, not fatal
        return {"title": "", "title_source": "", "dois": [], "first_text": "", "page_count": None}
    if _plausible_metadata_title(metadata_title):
        title, source = metadata_title.strip(), "metadata"
    else:
        title, source = _title_from_first_page(text), "first_page"
    return {
        "title": title,
        "title_source": source if title else "",
        "dois": extract_dois(metadata_text) + [doi for doi in extract_dois(text[:6000]) if doi not in extract_dois(metadata_text)],
        "first_text": text[:FIRST_TEXT_CHARS],
        "page_count": page_count,
    }


def legacy_ids_from_manifest(manifest: dict[str, Any]) -> dict[str, tuple[str, str, str]]:
    """sha256 -> (paper_id, parse_status, md_path) from the existing MinerU manifest."""
    result: dict[str, tuple[str, str, str]] = {}
    for item in (manifest.get("files") or {}).values():
        if not isinstance(item, dict) or not item.get("sha256"):
            continue
        match = _LEGACY_ID.match(str(item.get("data_id", "")))
        md_path = str(item.get("output_md") or "")
        status = str(item.get("status") or "")
        if status == "done" and md_path and not Path(md_path).exists():
            status = "missing_output"
        result[item["sha256"]] = (match.group(1) if match else "", status, md_path)
    return result


def register_pdfs(
    entries: dict[str, RegistryEntry],
    pdfs: list[Path],
    *,
    root: Path,
    manifest: dict[str, Any] | None = None,
    progress: Any = None,
    refresh_identity: bool = False,
    replace_paths: bool = False,
) -> dict[str, int]:
    """Add new PDFs (by content hash) and refresh paths / parse status. Returns counters."""
    counters = {"scanned": 0, "new": 0, "same_content_copies": 0}
    legacy = legacy_ids_from_manifest(manifest or {})
    seen_paths: dict[str, set[str]] = defaultdict(set)
    for pdf in pdfs:
        counters["scanned"] += 1
        sha = sha256_file(pdf)
        relative = str(pdf.resolve().relative_to(root.resolve())) if pdf.resolve().is_relative_to(root.resolve()) else str(pdf)
        seen_paths[sha].add(relative)
        if sha not in entries:
            identity = read_pdf_identity(pdf)
            dois = identity.pop("dois")
            entries[sha] = RegistryEntry(
                sha256=sha,
                file_name=pdf.name,
                size_mb=round(pdf.stat().st_size / 1e6, 3),
                doi=dois[0] if dois else None,
                registered_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
                **identity,
            )
            counters["new"] += 1
        elif refresh_identity:
            identity = read_pdf_identity(pdf)
            dois = identity.pop("dois")
            entries[sha] = entries[sha].model_copy(update={**identity, "doi": dois[0] if dois else None})
        if progress is not None:
            progress(counters["scanned"])
    for sha, paths in seen_paths.items():
        entry = entries[sha]
        merged = sorted(set(paths)) if replace_paths else sorted(set(entry.paths) | paths)
        counters["same_content_copies"] += max(0, len(paths) - 1)
        entry.paths = merged
    for sha, (paper_id, status, md_path) in legacy.items():
        if sha in entries:
            entry = entries[sha]
            if paper_id and not entry.paper_id:
                entry.paper_id = paper_id
            entry.parse_status, entry.md_path = status, md_path
    return counters


def assign_paper_ids(entries: dict[str, RegistryEntry], *, start: int = 101) -> int:
    """Give every unnumbered entry the next free id (P0101, P0102 ...). Stable across runs."""
    used = {entry.paper_id for entry in entries.values() if entry.paper_id}
    used_numbers = {int(paper_id[1:]) for paper_id in used if paper_id[1:].isdigit()}
    next_number = max([start - 1, *used_numbers]) + 1
    assigned = 0
    for entry in sorted(entries.values(), key=lambda item: (item.registered_at, item.sha256)):
        if entry.paper_id:
            continue
        entry.paper_id = f"P{next_number:04d}"
        next_number += 1
        assigned += 1
    return assigned


def _preference(entry: RegistryEntry) -> tuple[int, int, str]:
    """Which copy to keep: already parsed first, then more pages, then lowest id."""
    return (0 if entry.parse_status == "done" else 1, -(entry.page_count or 0), entry.paper_id)


def mark_duplicates(entries: dict[str, RegistryEntry]) -> dict[str, int]:
    for entry in entries.values():
        entry.duplicate_of, entry.duplicate_reason = None, ""
    counters = {"doi": 0, "title": 0}

    by_doi: dict[str, list[RegistryEntry]] = defaultdict(list)
    for entry in entries.values():
        if entry.doi:
            by_doi[entry.doi].append(entry)
    for group in by_doi.values():
        if len(group) < 2:
            continue
        keeper, *others = sorted(group, key=_preference)
        for other in others:
            # Same DOI but clearly different titles means a DOI extraction error, not a copy.
            if keeper.title and other.title and title_similarity(keeper.title, other.title) < 0.6:
                counters["doi_conflict"] = counters.get("doi_conflict", 0) + 1
                continue
            other.duplicate_of, other.duplicate_reason = keeper.paper_id, f"same DOI {keeper.doi}"
            counters["doi"] += 1

    blocks: dict[str, list[RegistryEntry]] = defaultdict(list)
    for entry in entries.values():
        normalized = normalize_title(entry.title)
        if entry.duplicate_of or len(normalized) < 30:
            continue
        blocks["p:" + normalized[:25]].append(entry)
        blocks["s:" + normalized[-25:]].append(entry)
    for group in blocks.values():
        if len(group) < 2:
            continue
        group = sorted(group, key=_preference)
        for index, keeper in enumerate(group):
            if keeper.duplicate_of:
                continue
            for other in group[index + 1 :]:
                if other.duplicate_of or other.sha256 == keeper.sha256:
                    continue
                if keeper.doi and other.doi and keeper.doi != other.doi:
                    continue  # different DOIs: genuinely different papers with similar titles
                if title_similarity(keeper.title, other.title) >= TITLE_DUPLICATE_THRESHOLD:
                    other.duplicate_of = keeper.paper_id
                    other.duplicate_reason = "near-identical title"
                    counters["title"] += 1
    return counters


def registry_summary(entries: dict[str, RegistryEntry]) -> dict[str, Any]:
    primary = [entry for entry in entries.values() if entry.is_primary]
    count = lambda values: dict(sorted(_counter(values).items()))  # noqa: E731
    return {
        "unique_files": len(entries),
        "copies_on_disk": sum(len(entry.paths) for entry in entries.values()),
        "duplicates_by_doi_or_title": len(entries) - len(primary),
        "primary_papers": len(primary),
        "with_doi": sum(1 for entry in primary if entry.doi),
        "with_title": sum(1 for entry in primary if entry.title),
        "unreadable": sum(1 for entry in primary if entry.page_count is None),
        "screen_label": count(entry.screen_label or "unscreened" for entry in primary),
        "parse_status": count(entry.parse_status or "not_parsed" for entry in primary),
    }


def _counter(values: Iterable[str]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for value in values:
        counts[value] += 1
    return dict(counts)


def write_summary(entries: dict[str, RegistryEntry], path: Path) -> dict[str, Any]:
    summary = registry_summary(entries)
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary
