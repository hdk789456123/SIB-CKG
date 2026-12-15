from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from backend.infrastructure.retrieval.figure_evidence import search_figure_evidence


def _row(image: Path, **changes):
    return {
        "paper_id": "P1", "figure_id": "Fig. 1", "image_path": str(image),
        "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
        "caption": "Cyclic voltammetry of Na3V2(PO4)3.",
        "description": {"figure_type": "cv", "reading_confidence": "high"},
        "model": "fixture", "prompt_version": "figure_v1", **changes,
    }


def _write(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return path


@pytest.fixture
def image_file(tmp_path):
    image = tmp_path / "image.png"
    image.write_bytes(b"original-image-bytes")
    return image


def test_search_marks_successful_content_hash_check_without_upgrading_visual_readout(tmp_path, image_file):
    row = _row(image_file)
    source = _write(tmp_path / "figures.jsonl", [row])
    doc = search_figure_evidence("cyclic voltammetry", source)[0]
    assert doc.metadata["image_integrity_status"] == "sha256_verified"
    assert doc.metadata["image_sha256"] == row["image_sha256"]
    assert doc.metadata["reading_confidence"] == "low"
    assert doc.metadata["visual_validation_status"] == "unvalidated"
    assert doc.metadata["numeric_use_allowed"] is False


@pytest.mark.parametrize("failure", ["missing", "mismatch", "directory"])
def test_unreadable_or_mismatched_image_is_not_returned(tmp_path, image_file, failure):
    row = _row(image_file)
    if failure == "missing":
        image_file.unlink()
    elif failure == "mismatch":
        image_file.write_bytes(b"replacement")
    else:
        image_file.unlink()
        image_file.mkdir()
    source = _write(tmp_path / "figures.jsonl", [row])
    assert search_figure_evidence("cyclic voltammetry", source) == []


def test_revalidates_image_on_cache_hit_even_when_mtime_and_size_are_restored(tmp_path, image_file):
    source = _write(tmp_path / "figures.jsonl", [_row(image_file)])
    assert search_figure_evidence("cyclic voltammetry", source)
    old = image_file.stat()
    image_file.write_bytes(b"X" * old.st_size)
    os.utime(image_file, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert search_figure_evidence("cyclic voltammetry", source) == []


def test_recovers_when_missing_or_corrupt_image_is_restored(tmp_path, image_file):
    original = image_file.read_bytes()
    source = _write(tmp_path / "figures.jsonl", [_row(image_file)])
    image_file.unlink()
    assert search_figure_evidence("cyclic voltammetry", source) == []
    image_file.write_bytes(original)
    assert len(search_figure_evidence("cyclic voltammetry", source)) == 1


def test_relative_image_path_is_resolved_from_sidecar_not_process_directory(tmp_path, image_file, monkeypatch):
    source = _write(tmp_path / "figures.jsonl", [_row(image_file, image_path=image_file.name)])
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    doc = search_figure_evidence("cyclic voltammetry", source)[0]
    assert doc.metadata["image_path"] == str(image_file.resolve())


def test_invalid_high_ranked_image_does_not_hide_valid_lower_candidate(tmp_path, image_file):
    invalid = _row(image_file, paper_id="P_BAD", image_path=str(tmp_path / "missing.png"),
                   caption="cyclic cyclic cyclic voltammetry voltammetry")
    valid = _row(image_file)
    source = _write(tmp_path / "figures.jsonl", [invalid, valid])
    docs = search_figure_evidence("cyclic voltammetry", source, top_k=1)
    assert len(docs) == 1 and docs[0].metadata["paper_id"] == "P1"


def test_replaced_sidecar_with_equal_size_and_restored_mtime_refreshes(tmp_path, image_file):
    row = _row(image_file)
    source = _write(tmp_path / "figures.jsonl", [row])
    assert search_figure_evidence("cyclic voltammetry", source)[0].metadata["paper_id"] == "P1"
    old = source.stat()
    replacement = _write(tmp_path / "replacement.jsonl", [{**row, "paper_id": "P2"}])
    assert replacement.stat().st_size == old.st_size
    os.utime(replacement, ns=(old.st_atime_ns, old.st_mtime_ns))
    replacement.replace(source)
    assert search_figure_evidence("cyclic voltammetry", source)[0].metadata["paper_id"] == "P2"


@pytest.mark.parametrize("field", ["caption", "description", "image_sha256"])
def test_conflicting_same_figure_and_model_is_not_resolved_by_file_order(tmp_path, image_file, field):
    first = _row(image_file)
    second = {**first, field: {
        "caption": "A contradictory caption with cyclic voltammetry.",
        "description": {"figure_type": "xrd"},
        "image_sha256": "0" * 64,
    }[field]}
    source = _write(tmp_path / "figures.jsonl", [first, second])
    assert search_figure_evidence("cyclic voltammetry", source) == []
    _write(source, [second, first])
    assert search_figure_evidence("cyclic voltammetry", source) == []


def test_identical_duplicate_is_deduplicated(tmp_path, image_file):
    row = _row(image_file)
    source = _write(tmp_path / "figures.jsonl", [row, row])
    assert len(search_figure_evidence("cyclic voltammetry", source)) == 1


def test_different_models_remain_distinct_candidates(tmp_path, image_file):
    row = _row(image_file)
    source = _write(tmp_path / "figures.jsonl", [row, {**row, "model": "another-fixture"}])
    docs = search_figure_evidence("cyclic voltammetry", source)
    assert {doc.metadata["model"] for doc in docs} == {"fixture", "another-fixture"}


def test_fifo_is_rejected_without_waiting_for_a_writer(tmp_path, image_file):
    row = _row(image_file)
    source = _write(tmp_path / "figures.jsonl", [row])
    image_file.unlink()
    os.mkfifo(image_file)
    assert search_figure_evidence("cyclic voltammetry", source) == []


def test_relative_symlink_is_rechecked_when_target_changes(tmp_path, image_file):
    alias = tmp_path / "alias.png"
    alias.symlink_to(image_file.name)
    row = _row(alias)
    source = _write(tmp_path / "figures.jsonl", [row])
    doc = search_figure_evidence("cyclic voltammetry", source)[0]
    assert doc.metadata["image_path"] == str(image_file.resolve())
    other = tmp_path / "other.png"
    other.write_bytes(b"different-image-bytes")
    alias.unlink()
    alias.symlink_to(other.name)
    assert search_figure_evidence("cyclic voltammetry", source) == []


def test_replacement_during_hash_read_is_rejected(tmp_path, image_file, monkeypatch):
    source = _write(tmp_path / "figures.jsonl", [_row(image_file)])
    real_fdopen = os.fdopen

    class ReplacingReader:
        def __init__(self, handle):
            self.handle = handle
            self.changed = False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.handle.close()

        def fileno(self):
            return self.handle.fileno()

        def read(self, size):
            block = self.handle.read(size)
            if not self.changed:
                replacement = tmp_path / "replaced.png"
                replacement.write_bytes(b"replacement-image")
                replacement.replace(image_file)
                self.changed = True
            return block

    monkeypatch.setattr(os, "fdopen", lambda *args, **kwargs: ReplacingReader(real_fdopen(*args, **kwargs)))
    assert search_figure_evidence("cyclic voltammetry", source) == []


def test_image_permission_error_does_not_break_other_retrieval(tmp_path, image_file, monkeypatch):
    source = _write(tmp_path / "figures.jsonl", [_row(image_file)])

    def denied(*args, **kwargs):
        raise PermissionError("synthetic unreadable image")

    monkeypatch.setattr(os, "open", denied)
    assert search_figure_evidence("cyclic voltammetry", source) == []
