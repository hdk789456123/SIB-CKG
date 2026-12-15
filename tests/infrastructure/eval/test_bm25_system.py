from __future__ import annotations

import hashlib
import json

import pytest

from backend.infrastructure.eval import bm25_system as bm
from backend.infrastructure.eval.qa_runner import SystemAnswer
from backend.infrastructure.ingestion.retrieval_corpus import build_retrieval_corpus


def snapshot(tmp_path):
    folder = tmp_path / "P1"
    folder.mkdir()
    pdf = folder / "paper.pdf"
    pdf.write_bytes(b"synthetic identity")
    md = folder / "full.md"
    md.write_text("Na3V2(PO4)3 capacity source.")
    (folder / "one_content_list.json").write_text(
        json.dumps(
            [
                {"type": "text", "text": "Na3V2(PO4)3 delivers 130 mAh/g at 1C.", "page_idx": 0},
                {"type": "text", "text": "The blue crystal is stable.", "page_idx": 1},
            ]
        )
    )
    registry = tmp_path / "registry.jsonl"
    registry.write_text(
        json.dumps(
            {
                "paper_id": "P1",
                "title": "NVP study",
                "doi": "10.test/a",
                "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
                "paths": [str(pdf)],
                "md_path": str(md),
                "parse_status": "done",
                "screen_label": "cathode_research",
                "duplicate_of": None,
            }
        )
        + "\n"
    )
    out = tmp_path / "snapshot"
    build_retrieval_corpus(registry, out, root=tmp_path)
    return out


def test_real_bm25_retrieves_from_bound_snapshot_without_embeddings(tmp_path):
    corpus = bm.FrozenBM25Corpus(snapshot(tmp_path))
    documents = corpus.search("Na3V2(PO4)3 capacity", top_k=1)
    assert len(documents) == 1
    assert documents[0].metadata["paper_id"] == "P1"
    assert "130" in documents[0].page_content
    assert corpus.metadata["retrieval_method"] == "bm25"


def test_baseline_cites_only_evidence_identifiers_actually_used_by_generator(tmp_path):
    prompts = []

    def generate(prompt):
        prompts.append(prompt)
        return SystemAnswer("130 mAh/g [E1]", cost_tokens=21)

    system = bm.BM25RAGSystem(bm.FrozenBM25Corpus(snapshot(tmp_path)), generate, top_k=2)
    answer = system.answer("Na3V2(PO4)3 capacity?")
    assert answer.cited_papers == ["P1"] and answer.cost_tokens == 21
    assert "[E1]" in prompts[0] and "130 mAh/g" in prompts[0]
    assert system.metadata["retrievals"][0]["selected_chunks"]
    assert len(system.metadata["retrievals"][0]["generation_prompt_sha256"]) == 64


def test_invalid_generated_citation_is_retained_as_an_unresolved_false_positive(tmp_path):
    system = bm.BM25RAGSystem(
        bm.FrozenBM25Corpus(snapshot(tmp_path)),
        lambda prompt: SystemAnswer("Reported [E1] and [E99]."),
    )
    answer = system.answer("Na3V2(PO4)3")
    assert answer.cited_papers == ["P1", "unresolved:E99"]


def test_uncited_retrieved_papers_are_not_reported_as_citations(tmp_path):
    system = bm.BM25RAGSystem(
        bm.FrozenBM25Corpus(snapshot(tmp_path)), lambda _: SystemAnswer("130 mAh/g")
    )
    assert system.answer("Na3V2(PO4)3").cited_papers == []


def test_empty_retrieval_refuses_without_calling_generator(tmp_path):
    def forbidden(prompt):
        pytest.fail("no evidence must not generate")

    system = bm.BM25RAGSystem(bm.FrozenBM25Corpus(snapshot(tmp_path)), forbidden)
    result = system.answer("unmatchableword123xyz")
    assert result.text == "No sufficient evidence." and result.cost_tokens == 0
    assert result.cited_papers == []


def test_changed_snapshot_or_source_is_rejected(tmp_path):
    directory = snapshot(tmp_path)
    chunk = directory / "chunk_preview.jsonl"
    chunk.write_text(chunk.read_text() + "\n")
    with pytest.raises(ValueError, match="SHA"):
        bm.FrozenBM25Corpus(directory)


@pytest.mark.parametrize("top_k", [0, -1, True, 1.5])
def test_invalid_topk_is_rejected(tmp_path, top_k):
    with pytest.raises(ValueError):
        bm.BM25RAGSystem(
            bm.FrozenBM25Corpus(snapshot(tmp_path)), lambda _: SystemAnswer("x"), top_k=top_k
        )
