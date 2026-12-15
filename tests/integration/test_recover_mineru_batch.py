from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts import recover_mineru_batch as recover


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def _write_registry(root: Path, entries: list[dict]) -> None:
    registry = root / "data/processed/corpus_registry.jsonl"
    registry.parent.mkdir(parents=True, exist_ok=True)
    registry.write_text(
        "\n".join(json.dumps(entry, ensure_ascii=False) for entry in entries) + "\n",
        encoding="utf-8",
    )


def test_build_data_id_map_finds_papers_outside_the_current_queue(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """A retry round only links its own 60 PDFs; older batches must still resolve.

    ``data_id`` is built from the paper title and then run through ``_safe_stem``, so a
    queue-only scan cannot reproduce it for a batch submitted in an earlier round.
    """
    monkeypatch.setattr(recover, "PROJECT_ROOT", tmp_path)
    papers = tmp_path / "data/raw/papers"
    papers.mkdir(parents=True)
    old_pdf = papers / "1n3w-5q5n.pdf"
    old_pdf.write_bytes(b"pdf-old")
    new_pdf = papers / "new.pdf"
    new_pdf.write_bytes(b"pdf-new")

    # A 60-character slug that happens to end in "_" — the case that broke the lookup.
    title = "computational studies on O2 P2 phase transition dynamics in layered oxide sodium cathode"
    _write_registry(tmp_path, [
        {"paper_id": "P0124", "title": title, "paths": ["data/raw/papers/1n3w-5q5n.pdf"]},
        {"paper_id": "P9999", "title": "new", "paths": ["data/raw/papers/new.pdf"]},
    ])

    queue_dir = tmp_path / "data/raw/mineru_queue"
    queue_dir.mkdir(parents=True)
    (queue_dir / "P9999_new.pdf").symlink_to(new_pdf)

    mapping = recover.build_data_id_map(queue_dir)

    old_key = f"P0124_computational_studies_on_o2_p2_phase_transition_dynamics_in-{_sha(old_pdf)}"
    assert mapping[old_key] == old_pdf.resolve()
    assert mapping[f"P9999_new-{_sha(new_pdf)}"] == new_pdf.resolve()


def test_build_data_id_map_skips_entries_whose_pdf_is_gone(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(recover, "PROJECT_ROOT", tmp_path)
    _write_registry(tmp_path, [
        {"paper_id": "P0001", "title": "gone", "paths": ["data/raw/papers/missing.pdf"]},
    ])
    queue_dir = tmp_path / "data/raw/mineru_queue"
    queue_dir.mkdir(parents=True)

    assert recover.build_data_id_map(queue_dir) == {}
