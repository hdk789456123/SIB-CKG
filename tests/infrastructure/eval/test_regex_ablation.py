from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from backend.infrastructure.eval import regex_ablation as module
from backend.infrastructure.eval.controlled_resources import (
    ControlledProtocol,
    ResourceNotReady,
    compile_controlled,
    preflight,
)
from backend.infrastructure.eval.extraction_io import regex_baseline_records
from backend.infrastructure.eval.workflow_protocol import BoundFile
from backend.infrastructure.graph.v2_retrieval import graph_v2_retrieve
from backend.infrastructure.ingestion.retrieval_corpus import build_retrieval_corpus, file_sha
from backend.infrastructure.retrieval.metadata_extraction import extract_metadata
from scripts.build_regex_ablation import main


@pytest.fixture
def inputs(tmp_path):
    registry = tmp_path / "registry.jsonl"
    source_rows = []
    for number, label in ((101, "cathode_research"), (102, "review")):
        folder = tmp_path / f"P{number}"
        folder.mkdir()
        pdf = folder / "paper.pdf"
        pdf.write_bytes(b"fixture pdf")
        md = folder / "full.md"
        md.write_text("fixture original Markdown")
        text = "Na3V2(PO4)3 delivers 130 mAh g-1 at 1C. Capacity retention 90% after 100 cycles."
        (folder / "fixture_content_list.json").write_text(
            json.dumps(
                [
                    {"type": "text", "text": text, "page_idx": 0},
                    {"type": "text", "text": text, "page_idx": 1},
                ]
            )
        )
        source_rows.append(
            {
                "paper_id": f"P{number}",
                "title": f"Paper {number}",
                "doi": f"10.test/{number}",
                "sha256": file_sha(pdf),
                "paths": [str(pdf)],
                "md_path": str(md),
                "parse_status": "done",
                "screen_label": label,
                "duplicate_of": None,
            }
        )
    registry.write_text("".join(json.dumps(r) + "\n" for r in source_rows))
    corpus = tmp_path / "corpus"
    build_retrieval_corpus(registry, corpus, root=tmp_path)
    graph = tmp_path / "original_graph"
    graph.mkdir()
    (graph / "nodes.jsonl").write_text(
        json.dumps(
            {
                "_label": "Publication",
                "_key": "P101",
                "id": "Publication:P101",
                "title": "Paper 101",
                "doi": "10.test/101",
                "year": 2025,
            }
        )
        + "\n"
    )
    (graph / "edges.jsonl").write_text("")
    contract = tmp_path / "encoding/contract.json"
    contract.parent.mkdir()
    contract.write_text("{}")

    def bind(path):
        return {"path": str(path), "sha256": file_sha(path)}

    def role(model, family="qwen"):
        return {
            "model": model,
            "family": family,
            "api_key_env": "TEST_KEY",
            "base_url_env": "TEST_URL",
        }

    root = Path(__file__).resolve().parents[3]
    values = {
        "schema_version": "controlled_workflow_protocol_v1",
        "primary": role("fixture-main"),
        "fast": role("fixture-fast"),
        "judge": role("fixture-judge", "deepseek"),
        "corpus_manifest": bind(corpus / "manifest.json"),
        "graph_nodes": bind(graph / "nodes.jsonl"),
        "graph_edges": bind(graph / "edges.jsonl"),
        "aliases": bind(root / "data/kg/aliases.csv"),
        "encoding_contract": bind(contract),
        "processed_dir": str(corpus),
        "chroma_dir": str(tmp_path / "index/chroma"),
        "bound_index_dir": str(tmp_path / "index"),
        "collection_name": "fixture",
        "embedding_model_dir": str(tmp_path / "model"),
        "reranker_model_dir": str(tmp_path / "model"),
        "graph_entity_model_dir": str(tmp_path / "model"),
        "reranker_files_sha256": {"model": "a" * 64},
        "graph_entity_files_sha256": {"model": "a" * 64},
    }
    protocol = ControlledProtocol.model_validate(values)
    path = tmp_path / "common.json"
    path.write_text(protocol.model_dump_json())
    return BoundFile(path=path, sha256=file_sha(path)), protocol, corpus


def adapted_protocol(common, out):
    data = common.model_dump(mode="json")
    for name, file in (
        ("graph_nodes", "nodes.jsonl"),
        ("graph_edges", "edges.jsonl"),
        ("regex_data_manifest", "manifest.json"),
    ):
        data[name] = {"path": str(out / file), "sha256": file_sha(out / file)}
    return ControlledProtocol.model_validate(data)


def test_uses_unchanged_native_extractor_converter_and_keeps_duplicate_witnesses(inputs):
    _, _, corpus = inputs
    records, materials, counts, papers = module.extract_candidates(corpus)
    expected = regex_baseline_records(
        [
            {
                **extract_metadata(row["page_content"]),
                "source": "P101_fixture",
                "evidence_text": row["page_content"][:500],
                "evidence_modality": row["metadata"]["modality"],
            }
            for row in module.rows(corpus / "chunk_preview.jsonl")
            if row["metadata"]["paper_id"] == "P101"
        ]
    )
    assert [row["_regex"]["native_record"] for row in records] == [
        r.model_dump(mode="json") for r in expected
    ]
    assert len(records) == 2 and counts["duplicate_candidates"] == 2 and papers == {"P101"}
    assert all(len(row["_regex"]["duplicate_origins"]) == 1 for row in records)
    assert all(
        row["_regex"]["training_eligible"] is False and row["grounding_status"] == ""
        for row in records
    )
    assert {r["unit"] for r in records} == {"mAh/g", "%"}
    assert {r["paper_id"] for r in materials} == {"P101"}


def test_build_and_full_source_graph_replay_are_independent_of_teacher_measurements(
    inputs, tmp_path
):
    binding, common, corpus = inputs
    before = {
        p: file_sha(p)
        for p in (
            binding.path,
            common.graph_nodes.path,
            common.graph_edges.path,
            corpus / "chunk_preview.jsonl",
        )
    }
    out = tmp_path / "regex"
    report = module.build_regex_graph(binding, out)
    protocol = adapted_protocol(common, out)
    verified = module.verify_regex_graph(protocol)
    assert verified["source_replay_verified"] and report["counts"]["research_papers"] == 1
    assert all(file_sha(p) == sha for p, sha in before.items())
    nodes = list(module.rows(out / "nodes.jsonl"))
    measurements = [n for n in nodes if n["_label"] == "Measurement"]
    assert len(measurements) == 2
    assert {n["grounding_status"] for n in measurements} == {""}
    assert all(
        n["claim_support"] == "not_assessed" and n["training_eligible"] is False
        for n in measurements
    )
    assert next(n for n in nodes if n["_label"] == "Publication")["year"] == 2025
    assert all(n["data_origin"] == "legacy_regex" and n["source_record_json"] for n in measurements)


def test_raw_formula_maximum_mismatch_is_retained_as_unverified_baseline_not_corrected(
    monkeypatch, tmp_path
):
    text = "NaMnO2 delivered 100 mAh g-1 at 1C; NaFeO2 delivered 200 mAh g-1 at 2C."
    row = {
        "page_content": text,
        "metadata": {
            "paper_id": "P101",
            "screen_label": "cathode_research",
            "chunk_id": "c1",
            "chunk_text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        },
    }
    monkeypatch.setattr(module, "iter_rows", lambda _: iter([row]))
    records, *_ = module.extract_candidates(tmp_path)
    assert records[0]["formula"] == "NaMnO2" and records[0]["value"] == 200
    assert records[0]["c_rate"] == 2 and records[0]["grounding_status"] == ""


def test_unknown_formula_is_not_replaced_by_teacher_or_invented_material(monkeypatch, tmp_path):
    text = "The sample delivered 150 mAh g-1."
    row = {
        "page_content": text,
        "metadata": {
            "paper_id": "P101",
            "screen_label": "cathode_research",
            "chunk_id": "c1",
            "chunk_text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        },
    }
    monkeypatch.setattr(module, "iter_rows", lambda _: iter([row]))
    records, *_ = module.extract_candidates(tmp_path)
    assert records[0]["formula"] is None and records[0]["material_mention"] == ""


def test_same_settings_as_s4_and_unlabelled_or_missing_manifest_is_rejected(inputs, tmp_path):
    binding, common, _ = inputs
    with pytest.raises(ResourceNotReady, match="recipe_manifest"):
        compile_controlled(common, "regex_data", {})
    out = tmp_path / "regex"
    module.build_regex_graph(binding, out)
    protocol = adapted_protocol(common, out)
    baseline = compile_controlled(common, "s4", {})
    candidate = compile_controlled(protocol, "regex_data", {})
    a, b = baseline.settings.model_dump(), candidate.settings.model_dump()
    assert {name for name in a if a[name] != b[name]} == {"graph_v2_dir"}
    assert baseline.features == candidate.features
    with pytest.raises(ResourceNotReady, match="recipe_manifest"):
        compile_controlled(protocol, "s4", {})


def test_model_or_raw_corpus_changes_are_not_smuggled_into_data_ablation(inputs, tmp_path):
    binding, common, _ = inputs
    out = tmp_path / "regex"
    module.build_regex_graph(binding, out)
    protocol = adapted_protocol(common, out)
    changed = protocol.model_copy(
        update={"primary": protocol.primary.model_copy(update={"model": "changed"})}
    )
    with pytest.raises(ResourceNotReady, match="common_configuration"):
        module.verify_regex_graph(changed)


def test_changed_artifacts_are_rejected_even_if_candidate_manifest_is_resigned(inputs, tmp_path):
    binding, common, _ = inputs
    out = tmp_path / "regex"
    module.build_regex_graph(binding, out)
    candidates = list(module.rows(out / "candidates.jsonl"))
    candidates[0]["value"] = 999
    (out / "candidates.jsonl").write_text(
        "".join(module.canonical_record(r) + "\n" for r in candidates)
    )
    manifest = json.loads((out / "manifest.json").read_text())
    manifest["artifacts_sha256"]["candidates.jsonl"] = file_sha(out / "candidates.jsonl")
    (out / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ResourceNotReady, match="source_replay"):
        module.verify_regex_graph(adapted_protocol(common, out))


def test_teacher_like_graph_injection_is_rejected_even_with_new_file_hashes(inputs, tmp_path):
    binding, common, _ = inputs
    out = tmp_path / "regex"
    module.build_regex_graph(binding, out)
    nodes = list(module.rows(out / "nodes.jsonl"))
    next(n for n in nodes if n["_label"] == "Measurement")["grounding_status"] = "pass"
    (out / "nodes.jsonl").write_text("".join(json.dumps(r) + "\n" for r in nodes))
    manifest = json.loads((out / "manifest.json").read_text())
    manifest["artifacts_sha256"]["nodes.jsonl"] = file_sha(out / "nodes.jsonl")
    (out / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ResourceNotReady, match="graph_replay"):
        module.verify_regex_graph(adapted_protocol(common, out))


def test_preflight_validates_regex_before_loading_models_and_rejects_missing_common_index(
    inputs, tmp_path, monkeypatch
):
    binding, common, _ = inputs
    out = tmp_path / "regex"
    module.build_regex_graph(binding, out)
    protocol = adapted_protocol(common, out)
    monkeypatch.setattr(
        "backend.infrastructure.retrieval.bound_index_store.runtime_index",
        lambda _: pytest.fail("index unavailable"),
    )
    with pytest.raises(ResourceNotReady, match="bound_index_manifest_missing"):
        preflight(protocol, compile_controlled(protocol, "regex_data", {}))


def test_existing_output_is_not_overwritten_and_cli_writes_an_explicit_recipe(inputs, tmp_path):
    binding, _, _ = inputs
    out = tmp_path / "regex"
    assert main(["--common-protocol", str(binding.path), "--out-dir", str(out)]) == 0
    assert (out / "protocol.json").is_file()
    with pytest.raises(FileExistsError):
        module.build_regex_graph(binding, out)


def test_native_graph_retrieval_can_read_unverified_regex_values_with_full_source_identity(
    inputs, tmp_path
):
    binding, _, _ = inputs
    out = tmp_path / "regex"
    module.build_regex_graph(binding, out)
    documents, _, _ = graph_v2_retrieve("Na3V2(PO4)3 capacity", graph_dir=out, top_k=5)
    assert documents
    metadata = documents[0].metadata
    assert metadata["grounding_status"] == "" and metadata["claim_support"] == "not_assessed"
    assert metadata["paper_id"] == "P101" and metadata["source_record_sha256"]
