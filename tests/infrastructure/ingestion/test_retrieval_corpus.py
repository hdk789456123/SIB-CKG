from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from backend.infrastructure.ingestion import retrieval_corpus as rc
from backend.infrastructure.retrieval.loader import load_chunk_documents


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))


def fixture(tmp_path, labels=("cathode_research", "review", "cathode_computational", "off_topic")):
    entries = []
    content = [
        {
            "type": "text",
            "text": "Na3V2(PO4)3 has reversible capacity 130 mAh/g at 1C. " * 5,
            "page_idx": 0,
        },
        {
            "type": "table",
            "table_body": "<table><tr><td>Na</td><td>123 mAh/g</td></tr></table>",
            "table_caption": ["Properties"],
            "table_footnote": [],
            "page_idx": 1,
        },
        {
            "type": "chart",
            "chart_caption": ["Cycle stability."],
            "chart_footnote": ["1C"],
            "page_idx": 1,
        },
        {"type": "image", "image_caption": [], "image_footnote": [], "page_idx": 1},
        {"type": "equation", "text": "x = 1", "page_idx": 1},
        {"type": "ref_text", "text": "Cited paper reported 999 mAh/g.", "page_idx": 1},
        {"type": "footer", "text": "Copyright holder", "page_idx": 1},
    ]
    for index, label in enumerate(labels, 1):
        folder = tmp_path / f"P{index}"
        folder.mkdir()
        pdf = folder / "paper.pdf"
        pdf.write_bytes(b"synthetic PDF identity" + bytes([index]))
        md = folder / "full.md"
        md.write_text("Existing parsed source.")
        (folder / "v1_content_list.json").write_text(json.dumps(content))
        entries.append(
            {
                "paper_id": f"P{index}",
                "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
                "paths": [str(pdf)],
                "title": f"Title {index}",
                "doi": f"10.test/{index}",
                "md_path": str(md),
                "screen_label": label,
                "parse_status": "done",
                "duplicate_of": None,
            }
        )
    registry = tmp_path / "registry.jsonl"
    write_jsonl(registry, entries)
    return registry, entries


def test_snapshot_uses_three_relevant_classes_and_never_indexes_off_topic_or_duplicates(tmp_path):
    registry, entries = fixture(tmp_path)
    duplicate = {**entries[0], "paper_id": "P9", "duplicate_of": "P1"}
    write_jsonl(registry, entries + [duplicate])
    output = tmp_path / "snapshot"
    report = rc.build_retrieval_corpus(registry, output, root=tmp_path, chunk_size=80, overlap=12)
    sources = [json.loads(s) for s in (output / "sources.jsonl").read_text().splitlines()]
    documents = load_chunk_documents(output / "chunk_preview.jsonl")
    assert len(sources) == 4 and report["indexed_papers"] == 3
    assert {d.metadata["paper_id"] for d in documents} == {"P1", "P2", "P3"}
    assert not any("999" in d.page_content or "Copyright" in d.page_content for d in documents)
    assert report["duplicates"] == 1 and report["excluded_papers"] == 1
    assert report["api_calls"] == 0 and report["quality_certified"] is False


def test_every_chunk_is_exact_source_field_slice_with_complete_coverage(tmp_path):
    registry, entries = fixture(tmp_path, ("cathode_research",))
    output = tmp_path / "snapshot"
    rc.build_retrieval_corpus(registry, output, root=tmp_path, chunk_size=80, overlap=12)
    original = json.loads((Path(entries[0]["md_path"]).parent / "v1_content_list.json").read_text())
    documents = load_chunk_documents(output / "chunk_preview.jsonl")
    covered = {}
    for document in documents:
        meta = document.metadata
        value = original[meta["content_item_index"]]
        for token in meta["source_pointer"].strip("/").split("/"):
            value = value[int(token)] if isinstance(value, list) else value[token]
        assert document.page_content == value[meta["source_char_start"] : meta["source_char_end"]]
        assert meta["page"] == original[meta["content_item_index"]]["page_idx"] + 1
        assert meta["source_field_sha256"] == hashlib.sha256(value.encode()).hexdigest()
        covered.setdefault(meta["source_pointer"], set()).update(
            range(meta["source_char_start"], meta["source_char_end"])
        )
    assert covered["/text"] == set(range(len(original[0]["text"]))) | set(
        range(len(original[4]["text"]))
    )
    assert any("<table>" in doc.page_content for doc in documents)
    assert len({d.metadata["chunk_id"] for d in documents}) == len(documents)


def test_known_incomplete_source_is_preserved_as_incomplete(tmp_path):
    registry, _ = fixture(tmp_path, ("cathode_research",))
    output = tmp_path / "snapshot"
    rc.build_retrieval_corpus(registry, output, root=tmp_path, known_incomplete={"P1"})
    assert all(
        d.metadata["source_completeness"] == "known_incomplete"
        for d in load_chunk_documents(output / "chunk_preview.jsonl")
    )


def test_different_content_list_versions_or_pdf_hash_mismatch_fail_without_output(tmp_path):
    registry, entries = fixture(tmp_path, ("cathode_research",))
    folder = Path(entries[0]["md_path"]).parent
    other = folder / "v2_content_list.json"
    other.write_text("[]")
    with pytest.raises(ValueError, match="ambiguous"):
        rc.build_retrieval_corpus(registry, tmp_path / "out", root=tmp_path)
    assert not (tmp_path / "out").exists()
    other.unlink()
    (folder / "paper.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="PDF|SHA"):
        rc.build_retrieval_corpus(registry, tmp_path / "out", root=tmp_path)


def test_identical_content_lists_are_allowed_and_recorded(tmp_path):
    registry, entries = fixture(tmp_path, ("cathode_research",))
    folder = Path(entries[0]["md_path"]).parent
    (folder / "v2_content_list.json").write_bytes((folder / "v1_content_list.json").read_bytes())
    output = tmp_path / "out"
    rc.build_retrieval_corpus(registry, output, root=tmp_path)
    source = json.loads((output / "sources.jsonl").read_text().splitlines()[0])
    assert len(source["equivalent_content_list_paths"]) == 2


@pytest.mark.parametrize("size,overlap", [(0, 0), (10, 10), (10, -1), (True, 0), (10, False)])
def test_invalid_chunk_parameters_are_rejected(tmp_path, size, overlap):
    registry, _ = fixture(tmp_path, ("cathode_research",))
    with pytest.raises(ValueError):
        rc.build_retrieval_corpus(
            registry, tmp_path / "out", root=tmp_path, chunk_size=size, overlap=overlap
        )


def test_output_is_exclusive_and_not_inside_source_directory(tmp_path):
    registry, entries = fixture(tmp_path, ("cathode_research",))
    output = tmp_path / "out"
    output.mkdir()
    (output / "keep").write_text("keep")
    with pytest.raises(FileExistsError):
        rc.build_retrieval_corpus(registry, output, root=tmp_path)
    assert (output / "keep").read_text() == "keep"
    with pytest.raises(ValueError, match="separate"):
        rc.build_retrieval_corpus(
            registry, Path(entries[0]["md_path"]).parent / "new", root=tmp_path
        )


def test_same_sources_and_options_create_identical_chunk_bytes(tmp_path):
    registry, _ = fixture(tmp_path, ("cathode_research",))
    a, b = tmp_path / "a", tmp_path / "b"
    rc.build_retrieval_corpus(registry, a, root=tmp_path)
    rc.build_retrieval_corpus(registry, b, root=tmp_path)
    assert (a / "chunk_preview.jsonl").read_bytes() == (b / "chunk_preview.jsonl").read_bytes()
