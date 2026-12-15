from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import replace
from pathlib import Path

import pytest
from langchain_core.documents import Document

from backend.config.settings import AppSettings
from backend.domain.citation import Citation
from backend.infrastructure.retrieval import figure_index
from backend.infrastructure.retrieval.citations import build_citations
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings


def _row(tmp_path, *, paper="P1", figure="Fig. 1", content="cyclic voltammetry"):
    image = tmp_path / f"{paper}-{figure.replace(' ', '_')}.png"
    image.write_bytes(b"test-image" + paper.encode() + figure.encode())
    return {
        "paper_id": paper,
        "figure_id": figure,
        "image_path": str(image),
        "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
        "caption": f"Na3V2(PO4)3 {content}",
        "description": {
            "figure_type": "cv",
            "reading_confidence": "high",
            "observations": [{"text": content, "value": 3.4, "unit": "V"}],
        },
        "model": "fixture-vlm",
        "prompt_version": "figure_v1",
    }


def _source(tmp_path, rows):
    p = tmp_path / "source.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return p


def _build(tmp_path, *, rows=None, model_path=None):
    rows = rows or [_row(tmp_path)]
    source = _source(tmp_path, rows)
    output = tmp_path / "index"
    pubs = {
        r["paper_id"]: {"title": f"Title {r['paper_id']}", "doi": f"10.1234/{r['paper_id']}"}
        for r in rows
    }
    figure_index.build_figure_index(source, output, publications=pubs, model_path=model_path)
    return source, output


def test_figure_bm25_build_retains_full_source_and_unreviewed_status(tmp_path):
    source, output = _build(tmp_path)
    docs = figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
    assert len(docs) == 1
    doc = docs[0]
    assert doc.metadata["source_input_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert doc.metadata["source_record_sha256"]
    assert doc.metadata["evidence_id"].startswith("Evidence:figure-description-")
    assert doc.metadata["publication_id"] == "Publication:P1"
    assert doc.metadata["reading_confidence"] == "low"
    assert doc.metadata["model_reading_confidence"] == "high"
    assert doc.metadata["numeric_use_allowed"] is False
    assert doc.metadata["measurement_eligible"] is False
    assert doc.metadata["claim_support"] == "not_assessed"
    assert "3.4" in doc.metadata["generated_description"]
    assert "3.4" not in doc.metadata["evidence_quote"]
    assert not {"value", "property", "conditions"} & doc.metadata.keys()
    nodes = [json.loads(s) for s in (output / "evidence_nodes.jsonl").read_text().splitlines()]
    assert {n["_label"] for n in nodes} == {"Evidence"}
    assert nodes[0]["numeric_use_allowed"] is False
    assert nodes[0]["quote"] == doc.metadata["evidence_quote"]
    assert json.loads((output / "manifest.json").read_text())["measurements_created"] == 0


def test_figure_index_never_replaces_existing_directory(tmp_path):
    source, output = _build(tmp_path)
    before = (output / "manifest.json").read_bytes()
    with pytest.raises(FileExistsError):
        figure_index.build_figure_index(source, output, publications={})
    assert (output / "manifest.json").read_bytes() == before


@pytest.mark.parametrize("kind", ["invalid", "duplicate", "conflict", "image_changed"])
def test_strict_build_rejects_lossy_source_set(tmp_path, kind):
    row = _row(tmp_path)
    rows = [row]
    if kind == "invalid":
        rows.append({"paper_id": "P2", "text": "lossy"})
    elif kind == "duplicate":
        rows.append(dict(row))
    elif kind == "conflict":
        rows.append({**row, "caption": "conflicting caption"})
    else:
        Path(row["image_path"]).write_bytes(b"changed")
    with pytest.raises(ValueError):
        _build(tmp_path, rows=rows)
    assert not (tmp_path / "index").exists()


def test_build_requires_bound_publication(tmp_path):
    source = _source(tmp_path, [_row(tmp_path)])
    with pytest.raises(ValueError, match="publication"):
        figure_index.build_figure_index(source, tmp_path / "index", publications={})


def test_candidate_sample_manifest_preserves_f017_style_missing_and_blank_labels(tmp_path):
    row = _row(tmp_path)
    source = _source(tmp_path, [row])
    candidates = tmp_path / "candidates.json"
    candidates.write_text(
        json.dumps(
            {
                "figures": [
                    {
                        "sample_id": "F001",
                        "paper_id": "P1",
                        "figure_id": "Fig. 1",
                        "image_sha256": row["image_sha256"],
                    },
                    {
                        "sample_id": "F002",
                        "paper_id": "P2",
                        "figure_id": "Fig. 2",
                        "image_sha256": "b" * 64,
                    },
                ]
            }
        )
    )
    labels = tmp_path / "figure_types.csv"
    labels.write_text(
        "image_sha256,paper_id,figure_id,image_path,caption,human_type,sample_id,annotator\n"
        f"{row['image_sha256']},P1,Fig. 1,{row['image_path']},{row['caption']},,F001,\n"
        f"{'b' * 64},P2,Fig. 2,missing.png,caption,,F002,\n"
    )
    preds = tmp_path / "predictions.json"
    preds.write_text(
        json.dumps(
            {
                "gold_sha256": hashlib.sha256(labels.read_bytes()).hexdigest(),
                "predictions": [
                    {"sample_id": "F001", "image_sha256": row["image_sha256"], "figure_type": "cv"}
                ],
            }
        )
    )
    run = tmp_path / "run_manifest.json"
    run.write_text(
        json.dumps(
            {
                "rows_in_frozen_sample": 2,
                "sample_ids_with_output": 1,
                "model": "fixture-vlm",
                "prompt_version": "figure_v1",
                "source_gold_csv_sha256": hashlib.sha256(labels.read_bytes()).hexdigest(),
            }
        )
    )
    output = tmp_path / "index"
    figure_index.build_figure_index(
        source,
        output,
        publications={"P1": {"title": "Title P1"}},
        candidate_catalog_path=candidates,
        predictions_path=preds,
        figure_types_path=labels,
        run_manifest_path=run,
    )
    indexed = figure_index.search_indexed_figure_documents(
        "cyclic voltammetry", output, mode="bm25"
    )
    assert len(indexed) == 1
    assert indexed[0].metadata["visual_sample_id"] == "F001"
    assert indexed[0].metadata["model_predicted_type"] == "cv"
    citation = Citation.model_validate(build_citations(indexed)[0])
    assert citation.visual_sample_id == "F001"
    assert citation.model_predicted_type == "cv"
    binding = json.loads((output / "candidate_binding.json").read_text())
    assert binding["missing_candidate_ids"] == ["F002"]
    assert binding["human_fields_blank"] is True
    copied_labels = list(
        csv.DictReader(io.StringIO((output / "figure_type_review.csv").read_text()))
    )
    assert all(not r["human_type"] and not r["annotator"] for r in copied_labels)
    source.write_text(
        json.dumps({**row, "caption": row["caption"].replace("cyclic", "\ncyclic")}) + "\n"
    )
    figure_index.build_figure_index(
        source,
        tmp_path / "whitespace-only",
        publications={"P1": {"title": "Title P1"}},
        candidate_catalog_path=candidates,
        predictions_path=preds,
        figure_types_path=labels,
        run_manifest_path=run,
    )
    whitespace_binding = json.loads(
        (tmp_path / "whitespace-only/candidate_binding.json").read_text()
    )
    assert whitespace_binding["caption_whitespace_only_sample_ids"] == ["F001"]
    # Identical image bytes must not authorize a different paper, panel, caption or model.
    for field, new_value in [
        ("paper_id", "P2"),
        ("figure_id", "Fig. 99"),
        ("caption", "different caption"),
        ("model", "different-model"),
    ]:
        source.write_text(json.dumps({**row, field: new_value}) + "\n")
        with pytest.raises(ValueError, match="full FigureRecord"):
            figure_index.build_figure_index(
                source,
                tmp_path / f"reject-{field}",
                publications={"P1": {"title": "Title P1"}, "P2": {"title": "Title P2"}},
                candidate_catalog_path=candidates,
                predictions_path=preds,
                figure_types_path=labels,
                run_manifest_path=run,
            )


def test_queries_do_not_mutate_cached_evidence_and_unknown_formula_does_not_broaden(tmp_path):
    _, output = _build(tmp_path)
    docs = figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
    docs[0].metadata["numeric_use_allowed"] = True
    assert (
        figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")[
            0
        ].metadata["numeric_use_allowed"]
        is False
    )
    assert (
        figure_index.search_indexed_figure_documents(
            "Na99XeO99 cyclic voltammetry", output, mode="bm25"
        )
        == []
    )
    assert (
        figure_index.search_indexed_figure_documents(
            "Na3V2(PO4)3 NaFePO4 cyclic voltammetry", output, mode="bm25"
        )
        == []
    )
    assert (
        figure_index.search_indexed_figure_documents("zzzzzzzzunknown", output, mode="bm25") == []
    )


@pytest.mark.parametrize(
    "target",
    [
        "records.jsonl",
        "documents.jsonl",
        "vectors.json",
        "embedding_windows.jsonl",
        "evidence_nodes.jsonl",
    ],
)
def test_tampered_artifact_is_rejected(tmp_path, target):
    _, output = _build(tmp_path)
    assert figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
    with (output / target).open("a") as f:
        f.write("changed")
    assert (
        figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
        == []
    )


def test_rewritten_manifest_cannot_promote_indexed_model_reading(tmp_path):
    _, output = _build(tmp_path)
    path = output / "documents.jsonl"
    obj = json.loads(path.read_text())
    obj["metadata"]["numeric_use_allowed"] = True
    path.write_text(json.dumps(obj) + "\n")
    manifest = json.loads((output / "manifest.json").read_text())
    manifest["artifacts_sha256"]["documents.jsonl"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (output / "manifest.json").write_text(json.dumps(manifest))
    assert (
        figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
        == []
    )


def test_source_and_image_changes_are_rejected_on_cached_query(tmp_path):
    source, output = _build(tmp_path)
    assert figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
    source.write_text(source.read_text() + "\n")
    assert (
        figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
        == []
    )


def test_image_changes_are_rejected_without_changing_index(tmp_path):
    row = _row(tmp_path)
    _, output = _build(tmp_path, rows=[row])
    assert figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
    Path(row["image_path"]).write_bytes(b"changed")
    assert (
        figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
        == []
    )


def test_bound_publication_registry_change_disables_index(tmp_path):
    row = _row(tmp_path)
    source = _source(tmp_path, [row])
    registry = tmp_path / "registry.jsonl"
    entry = {"paper_id": "P1", "title": "Title P1", "doi": "10.1234/P1"}
    registry.write_text(json.dumps(entry) + "\n")
    output = tmp_path / "index"
    figure_index.build_figure_index(
        source,
        output,
        publications={
            "P1": {
                "title": entry["title"],
                "doi": entry["doi"],
                "record_sha256": hashlib.sha256(
                    json.dumps(
                        entry, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                    ).encode()
                ).hexdigest(),
            }
        },
        publication_registry_path=registry,
        publication_registry_sha256=hashlib.sha256(registry.read_bytes()).hexdigest(),
    )
    assert figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
    registry.write_text(json.dumps({**entry, "doi": "10.1234/changed"}) + "\n")
    assert (
        figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")
        == []
    )


def test_dense_uses_bound_local_encoder_and_rejects_model_changes(tmp_path, monkeypatch):
    model = tmp_path / "local-model"
    model.mkdir()
    (model / "weights.bin").write_bytes(b"local")
    calls = []

    def factory(path):
        assert path == model
        calls.append(path)
        return lambda texts: [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(figure_index, "build_local_graph_embedder", factory)
    monkeypatch.setattr(
        figure_index,
        "_description_token_contract",
        lambda path, documents: (
            {
                "configured_model_max_seq_length": 512,
                "description_token_count_min": 20,
                "description_token_count_max": 685,
                "description_rows_over_limit": 1,
                "embedding_windows": 2,
                "window_overlap_tokens": 64,
                "query_truncation": "test fixture",
            },
            ["first overlapping window", "second overlapping window"],
            [0, 0],
            [
                {
                    "document_index": 0,
                    "token_start": 0,
                    "token_end": 448,
                    "source_token_count": 685,
                    "text": "first overlapping window",
                    "text_sha256": hashlib.sha256(b"first overlapping window").hexdigest(),
                },
                {
                    "document_index": 0,
                    "token_start": 384,
                    "token_end": 685,
                    "source_token_count": 685,
                    "text": "second overlapping window",
                    "text_sha256": hashlib.sha256(b"second overlapping window").hexdigest(),
                },
            ],
        ),
    )
    _, output = _build(tmp_path, model_path=model)
    assert figure_index.search_indexed_figure_documents("curves", output, mode="dense")
    assert len(calls) == 2
    manifest = json.loads((output / "manifest.json").read_text())
    vector_payload = json.loads((output / "vectors.json").read_text())
    assert manifest["token_contract"]["embedding_windows"] == 2
    assert vector_payload["document_indices"] == [0, 0]
    windows = [json.loads(s) for s in (output / "embedding_windows.jsonl").read_text().splitlines()]
    assert [(w["token_start"], w["token_end"]) for w in windows] == [(0, 448), (384, 685)]
    (model / "weights.bin").write_bytes(b"new-local")
    assert figure_index.search_indexed_figure_documents("curves", output, mode="dense") == []
    # BM25 still works without loading a changed or unavailable dense encoder.
    assert figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")


def test_remote_model_identifier_and_nonfinite_vectors_rejected(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="local model"):
        _build(tmp_path, model_path=Path("BAAI/remote-model"))
    model = tmp_path / "local"
    model.mkdir()
    (model / "weights").write_bytes(b"local")
    monkeypatch.setattr(
        figure_index,
        "_description_token_contract",
        lambda path, documents: (
            {
                "configured_model_max_seq_length": 512,
                "description_token_count_min": 20,
                "description_token_count_max": 40,
                "description_rows_over_limit": 0,
                "embedding_windows": len(documents),
                "window_overlap_tokens": 64,
                "query_truncation": "test fixture",
            },
            [d.metadata["generated_description"] for d in documents],
            list(range(len(documents))),
            [
                {
                    "document_index": i,
                    "token_start": 0,
                    "token_end": 3,
                    "source_token_count": 3,
                    "text": d.metadata["generated_description"],
                    "text_sha256": hashlib.sha256(
                        d.metadata["generated_description"].encode()
                    ).hexdigest(),
                }
                for i, d in enumerate(documents)
            ],
        ),
    )
    monkeypatch.setattr(
        figure_index,
        "build_local_graph_embedder",
        lambda _: lambda texts: [[float("nan")]] * len(texts),
    )
    with pytest.raises(ValueError, match="finite"):
        _build(tmp_path, model_path=model)


def test_normal_citation_retains_numeric_restrictions(tmp_path):
    _, output = _build(tmp_path)
    doc = figure_index.search_indexed_figure_documents("cyclic voltammetry", output, mode="bm25")[0]
    result = Citation.model_validate(build_citations([doc])[0])
    assert result.numeric_use_allowed is False
    assert result.measurement_eligible is False
    assert result.source_record_sha256 == doc.metadata["source_record_sha256"]
    assert result.evidence_quote == doc.metadata["evidence_quote"]
    assert result.paper_id == "P1"
    assert result.model == "fixture-vlm"
    assert result.prompt_version == "figure_v1"
    assert result.visual_validation_status == "unvalidated"
    assert result.numeric_use_allowed is False
    assert result.model == "fixture-vlm"
    assert result.prompt_version == "figure_v1"


def test_default_off_and_optional_index_fused_only_in_figure_search(tmp_path, monkeypatch):
    from backend.infrastructure.retrieval import search

    _, output = _build(tmp_path)
    runtime = RetrievalRuntimeSettings.from_app_settings(
        AppSettings(_env_file=None, project_root=tmp_path)
    )
    assert runtime.figure_index_dir is None
    monkeypatch.setattr(
        search,
        "_candidate_pool",
        lambda **_: [Document(page_content="native text", metadata={"modality": "text"})],
    )
    assert search.search_figure_documents("cyclic voltammetry", runtime) == []
    configured = replace(runtime, figure_index_dir=output)
    docs = search.search_figure_documents("cyclic voltammetry", configured, mode="bm25")
    assert len(docs) == 1 and docs[0].metadata["numeric_use_allowed"] is False
    assert [
        d.page_content for d in search.search_text_documents("cyclic voltammetry", configured)
    ] == ["native text"]
    assert search.search_figure_documents("cyclic voltammetry", configured, top_k=0) == []


def test_research_retrieval_service_uses_optional_figure_index(tmp_path, monkeypatch):
    from backend.infrastructure.research import retrieval

    _, output = _build(tmp_path)
    runtime = RetrievalRuntimeSettings.from_app_settings(
        AppSettings(_env_file=None, project_root=tmp_path)
    )
    runtime = replace(runtime, figure_index_dir=output)
    monkeypatch.setattr(retrieval, "search_text_documents", lambda *a, **k: [])
    monkeypatch.setattr(retrieval, "search_table_documents", lambda *a, **k: [])
    monkeypatch.setattr(retrieval, "search_image_documents", lambda *a, **k: [])
    monkeypatch.setattr(retrieval, "search_equation_documents", lambda *a, **k: [])
    result = retrieval.RetrievalService(runtime)._search(query="cyclic voltammetry", mode="bm25")
    assert len(result["figure"]) == 1
    assert result["figure"][0].metadata["visual_validation_status"] == "unvalidated"
    assert result["figure"][0].metadata["numeric_use_allowed"] is False


def test_unreviewed_figure_numbers_do_not_become_experimental_records():
    from backend.infrastructure.retrieval.extract import extract_records

    text = "Na3V2(PO4)3 delivers 125 mAh/g and retains 95% after 100 cycles."
    regular = Document(page_content=text, metadata={"modality": "text", "source_name": "paper"})
    assert extract_records([regular])
    generated = Document(
        page_content=text,
        metadata={
            "modality": "figure",
            "source_name": "paper",
            "numeric_use_allowed": False,
            "measurement_eligible": False,
        },
    )
    assert extract_records([generated]) == []
    assert extract_records([generated, regular]) == extract_records([regular])


def test_optional_figure_search_survives_native_index_failure_but_text_keeps_error(
    tmp_path, monkeypatch
):
    from backend.infrastructure.retrieval import search

    _, output = _build(tmp_path)
    runtime = RetrievalRuntimeSettings.from_app_settings(
        AppSettings(_env_file=None, project_root=tmp_path)
    )
    configured = replace(runtime, figure_index_dir=output)

    def unavailable(**kwargs):
        raise RuntimeError("native index unavailable")

    monkeypatch.setattr(search, "_candidate_pool", unavailable)
    docs = search.search_figure_documents("cyclic voltammetry", configured, mode="bm25")
    assert len(docs) == 1 and docs[0].metadata["numeric_use_allowed"] is False
    with pytest.raises(RuntimeError, match="native index"):
        search.search_figure_documents("query", runtime, mode="bm25")
    with pytest.raises(RuntimeError, match="native index"):
        search.search_text_documents("query", configured, mode="bm25")


def test_figure_index_setting_resolves_under_project_root(tmp_path, monkeypatch):
    monkeypatch.setenv("FIGURE_INDEX_DIR", "outputs/figures/index")
    runtime = RetrievalRuntimeSettings.from_app_settings(
        AppSettings(_env_file=None, project_root=tmp_path)
    )
    assert runtime.figure_index_dir == tmp_path / "outputs/figures/index"
