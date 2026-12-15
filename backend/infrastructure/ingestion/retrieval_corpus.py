"""Build immutable retrieval text from registry-bound MinerU source fields."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from backend.infrastructure.eval.figures import _rename_new_directory

SCHEMA = "registry_retrieval_corpus_v1"
RETRIEVAL_LABELS = frozenset({"cathode_research", "review", "cathode_computational"})
TEXT_FIELDS = {
    "text": ("text",),
    "equation": ("text",),
    "table": ("table_body", "table_caption", "table_footnote"),
    "chart": ("chart_caption", "chart_footnote"),
    "image": ("image_caption", "image_footnote"),
}
MODALITIES = {
    "text": "text",
    "equation": "equation",
    "table": "table",
    "chart": "figure_caption",
    "image": "figure_caption",
}


def file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def canonical(value: Any) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def value_sha(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate source JSON key")
        result[key] = value
    return result


def _load(text: str):
    return json.loads(
        text,
        object_pairs_hook=_unique,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite source JSON")),
    )


def source_fields(item: dict) -> list[tuple[str, str]]:
    """Return exact strings and item-local JSON pointers, with no scientific inference."""
    result = []
    for field in TEXT_FIELDS.get(item.get("type"), ()):
        value = item.get(field)
        if value is None:
            continue
        if isinstance(value, str):
            if value.strip():
                result.append(("/" + field, value))
        elif isinstance(value, list):
            for i, text in enumerate(value):
                if not isinstance(text, str):
                    raise ValueError("source textual list contains a nonstring value")
                if text.strip():
                    result.append((f"/{field}/{i}", text))
        else:
            raise ValueError("source textual field has an unsupported type")
    return result


def build_retrieval_corpus(
    registry_path: Path,
    out_dir: Path,
    *,
    root: Path,
    chunk_size: int = 900,
    overlap: int = 150,
    known_incomplete: set[str] | None = None,
    expected_primary: int | None = None,
) -> dict:
    if (
        type(chunk_size) is not int
        or type(overlap) is not int
        or chunk_size <= 0
        or not 0 <= overlap < chunk_size
    ):
        raise ValueError("chunk size and overlap must be integers with 0 <= overlap < size")
    if out_dir.exists() or out_dir.is_symlink():
        raise FileExistsError("retrieval snapshot directory already exists")
    registry_path = registry_path.resolve()
    root = root.resolve()
    registry = [_load(line) for line in registry_path.read_text().splitlines() if line.strip()]
    ids = [row["paper_id"] for row in registry]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate registry paper IDs")
    primary = sorted(
        (row for row in registry if not row.get("duplicate_of")), key=lambda row: row["paper_id"]
    )
    if expected_primary is not None and len(primary) != expected_primary:
        raise ValueError("primary paper count differs from declared corpus size")
    for row in registry:
        if row.get("duplicate_of") and row["duplicate_of"] not in set(ids):
            raise ValueError("duplicate registry alias has no primary target")
    known_incomplete = set(known_incomplete or ())
    if not known_incomplete <= {
        r["paper_id"] for r in primary if r.get("screen_label") in RETRIEVAL_LABELS
    }:
        raise ValueError("known-incomplete note must refer to an included primary source")
    for row in primary:
        md = Path(row.get("md_path") or "")
        md = md if md.is_absolute() else root / md
        if out_dir.resolve().is_relative_to(md.parent.resolve()):
            raise ValueError("retrieval output must be separate from source directory")
    inputs = {str(registry_path): file_sha(registry_path)}
    source_rows = []
    excluded = [
        {
            "paper_id": r["paper_id"],
            "reason": "duplicate",
            "duplicate_of": r["duplicate_of"],
            "registry_record_sha256": value_sha(r),
        }
        for r in registry
        if r.get("duplicate_of")
    ]
    source_counts, chunk_counts, skipped_types = Counter(), Counter(), Counter()
    total_fields = total_chunks = 0
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        with (staging / "chunk_preview.jsonl").open("w", encoding="utf-8") as output:
            for row in primary:
                paper = row["paper_id"]
                label = row.get("screen_label")
                basic = {
                    "paper_id": paper,
                    "title": row.get("title"),
                    "doi": row.get("doi"),
                    "screen_label": label,
                    "registry_record_sha256": value_sha(row),
                    "registered_pdf_sha256": row.get("sha256"),
                }
                source_counts[label] += 1
                if label not in RETRIEVAL_LABELS:
                    source_rows.append(
                        {
                            **basic,
                            "indexed": False,
                            "reason": "out_of_scope_label",
                            "chunk_count": 0,
                        }
                    )
                    excluded.append({**basic, "reason": "out_of_scope_label"})
                    continue
                if row.get("parse_status") != "done":
                    raise ValueError(f"included paper is not parsed: {paper}")
                md = Path(row["md_path"])
                md = (md if md.is_absolute() else root / md).resolve()
                inputs[str(md)] = file_sha(md)
                candidates = sorted(md.parent.glob("*_content_list.json"))
                if not candidates:
                    raise ValueError(f"no content list for {paper}")
                hashes = {str(path.resolve()): file_sha(path) for path in candidates}
                if len(set(hashes.values())) != 1:
                    raise ValueError(f"ambiguous content list versions for {paper}")
                inputs.update(hashes)
                content_path = candidates[0].resolve()
                content_hash = hashes[str(content_path)]
                pdfs = [
                    Path(path) if Path(path).is_absolute() else root / path
                    for path in row.get("paths", [])
                ]
                pdf = next((p.resolve() for p in pdfs if p.is_file()), None)
                if pdf is None or file_sha(pdf) != row.get("sha256"):
                    raise ValueError(f"PDF SHA mismatch or unavailable for {paper}")
                inputs[str(pdf)] = row["sha256"]
                content = _load(content_path.read_text())
                if not isinstance(content, list) or any(
                    not isinstance(item, dict) for item in content
                ):
                    raise ValueError("content list must contain objects")
                paper_chunks = paper_fields = 0
                for item_index, item in enumerate(content):
                    kind = item.get("type")
                    fields = source_fields(item)
                    if not fields:
                        skipped_types[str(kind)] += 1
                        continue
                    page = item.get("page_idx")
                    if type(page) is not int or page < 0:
                        raise ValueError(f"invalid source page index: {paper}:{item_index}")
                    item_hash = value_sha(item)
                    for pointer, text in fields:
                        total_fields += 1
                        paper_fields += 1
                        text_hash = hashlib.sha256(text.encode()).hexdigest()
                        start = 0
                        while start < len(text):
                            end = min(len(text), start + chunk_size)
                            chunk = text[start:end]
                            identity = {
                                "schema": SCHEMA,
                                "paper_id": paper,
                                "pdf_sha256": row["sha256"],
                                "content_list_sha256": content_hash,
                                "item_index": item_index,
                                "pointer": pointer,
                                "start": start,
                                "end": end,
                            }
                            metadata = {
                                "chunk_id": "retrieval:" + value_sha(identity),
                                "paper_id": paper,
                                "source": str(md),
                                "source_name": row.get("title") or paper,
                                "source_title": row.get("title") or paper,
                                "display_name": row.get("title") or paper,
                                "original_source_name": pdf.name,
                                "original_source": str(pdf),
                                "doi": row.get("doi"),
                                "source_sha256": row["sha256"],
                                "source_markdown_sha256": inputs[str(md)],
                                "content_list_path": str(content_path),
                                "content_list_sha256": content_hash,
                                "content_item_index": item_index,
                                "content_item_sha256": item_hash,
                                "source_pointer": pointer,
                                "source_char_start": start,
                                "source_char_end": end,
                                "source_field_sha256": text_hash,
                                "chunk_text_sha256": hashlib.sha256(chunk.encode()).hexdigest(),
                                "page": page + 1,
                                "source_page_index": page,
                                "source_content_type": kind,
                                "modality": MODALITIES[kind],
                                "screen_label": label,
                                "cathode_family": row.get("screen_family"),
                                "source_completeness": "known_incomplete"
                                if paper in known_incomplete
                                else "not_independently_certified",
                                "retrieval_snapshot_schema": SCHEMA,
                                "source_transform": "exact_character_slice",
                            }
                            output.write(
                                canonical({"page_content": chunk, "metadata": metadata}) + "\n"
                            )
                            chunk_counts[MODALITIES[kind]] += 1
                            total_chunks += 1
                            paper_chunks += 1
                            if end == len(text):
                                break
                            start = end - overlap
                if not paper_chunks:
                    raise ValueError(f"included paper has no textual source fields: {paper}")
                source_rows.append(
                    {
                        **basic,
                        "indexed": True,
                        "chunk_count": paper_chunks,
                        "field_count": paper_fields,
                        "pdf_path": str(pdf),
                        "markdown_path": str(md),
                        "markdown_sha256": inputs[str(md)],
                        "content_list_path": str(content_path),
                        "content_list_sha256": content_hash,
                        "equivalent_content_list_paths": sorted(hashes),
                        "source_completeness": "known_incomplete"
                        if paper in known_incomplete
                        else "not_independently_certified",
                    }
                )
        for name, rows in (("sources.jsonl", source_rows), ("excluded_sources.jsonl", excluded)):
            (staging / name).write_text(
                "".join(canonical(row) + "\n" for row in rows), encoding="utf-8"
            )
        for path, digest in inputs.items():
            if file_sha(Path(path)) != digest:
                raise ValueError("retrieval source changed during snapshot construction")
        report = {
            "schema": SCHEMA,
            "registry_path": str(registry_path),
            "registry_rows": len(registry),
            "primary_papers": len(primary),
            "indexed_papers": sum(s["indexed"] for s in source_rows),
            "excluded_papers": sum(not s["indexed"] for s in source_rows),
            "duplicates": len(registry) - len(primary),
            "source_classes": dict(source_counts),
            "chunk_size": chunk_size,
            "overlap": overlap,
            "textual_fields": total_fields,
            "chunks": total_chunks,
            "chunks_by_modality": dict(chunk_counts),
            "skipped_content_types": dict(skipped_types),
            "known_incomplete_papers": sorted(known_incomplete),
            "inputs_sha256": inputs,
            "api_calls": 0,
            "gpu_training": False,
            "quality_certified": False,
            "default_configuration_changed": False,
            "dense_index_built": False,
            "image_index_built": False,
            "implementation_sha256": file_sha(Path(__file__)),
            "artifacts_sha256": {p.name: file_sha(p) for p in staging.iterdir()},
        }
        (staging / "manifest.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        )
        _rename_new_directory(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return report
