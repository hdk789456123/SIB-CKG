from __future__ import annotations

import hashlib
import importlib
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest
from langchain_core.documents import Document

from backend.config.settings import AppSettings
from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder
from backend.infrastructure.graph.kg_store import write_graph_files
from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord
from backend.infrastructure.retrieval.graph_retrieval import retrieve_graph_context
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings


def _module():
    try:
        return importlib.import_module("backend.infrastructure.graph.v2_retrieval")
    except ModuleNotFoundError as error:
        pytest.fail(f"offline v2 graph consumer is missing: {error}")


def _graph(directory: Path):
    builder = KnowledgeGraphBuilder()
    for paper_id, value, rate in (("P1", 118, 0.1), ("P2", 95, 5.0)):
        builder.add_measurement(MeasurementRecord(
            paper_id=paper_id, material_mention="sample-NASICON", formula="Na3V2(PO4)3",
            property="specific_capacity", value=value, unit="mAh/g", c_rate=rate,
            voltage_low_V=2.0, voltage_high_V=3.8, cycle_number=50, temperature_C=25,
            grounding_status="pass", grounding_similarity=1.0, chunk_id=f"chunk-{paper_id}",
            evidence_quote=f"NVP delivers {value} mAh/g at {rate} C after 50 cycles.",
            extraction_run_id="test-fixture",
        ))
        builder.add_publication(paper_id, title=f"Cathode study {paper_id}", doi=f"10.1234/{paper_id}", year=2024)
    builder.add_measurement(MeasurementRecord(
        paper_id="P3", material_mention="NNMO", formula="Na0.67Ni0.33Mn0.67O2",
        property="specific_capacity", value=130, unit="mAh/g", c_rate=0.2,
        grounding_status="pass", evidence_quote="NNMO delivers 130 mAh/g at 0.2 C.",
    ))
    builder.add_publication("P3", title="Layered oxide study")
    return write_graph_files(builder.graph, directory)


def test_v2_consumer_preserves_conditions_measurement_specific_quotes_and_publication(tmp_path):
    module = _module()
    directory = tmp_path / "v2.0"
    _graph(directory)
    aliases = tmp_path / "aliases.csv"
    aliases.write_text("alias,formula\nNVP,Na3V2(PO4)3\n")
    documents, entities, summaries = module.graph_v2_retrieve(
        "NVP 的容量和测试条件？", graph_dir=directory, aliases_path=aliases, top_k=5
    )
    assert documents and entities and summaries == []
    assert len(documents) == 2
    by_paper = {doc.metadata["paper_id"]: doc for doc in documents}
    first = by_paper["P1"]
    assert all(text in first.page_content for text in (
        "118", "mAh/g", "c_rate=0.1", "voltage_low_V=2", "voltage_high_V=3.8",
        "cycle_number=50", "temperature_C=25", "NVP delivers 118 mAh/g", "Cathode study P1", "P1",
    ))
    assert first.metadata["evidence_quote"] == "NVP delivers 118 mAh/g at 0.1 C after 50 cycles."
    assert first.metadata["source_name"] == "Cathode study P1"
    assert first.metadata["chunk_id"] == "chunk-P1"
    assert first.metadata["doi"] == "10.1234/P1"
    assert first.metadata["conditions"]["c_rate"] == 0.1
    assert "NVP delivers 95 mAh/g" not in first.page_content


def test_v2_consumer_matches_equivalent_fractional_formula_and_source_title(tmp_path):
    module = _module()
    directory = tmp_path / "v2.0"
    _graph(directory)
    documents, entities, _ = module.graph_v2_retrieve("Na2/3Ni1/3Mn2/3O2 capacity", graph_dir=directory)
    assert len(documents) == 1 and documents[0].metadata["paper_id"] == "P3"
    assert "130" in documents[0].page_content and entities
    documents, _, _ = module.graph_v2_retrieve("Cathode study P2", graph_dir=directory)
    assert len(documents) == 1 and documents[0].metadata["paper_id"] == "P2"


def test_v2_cache_invalidates_for_nodes_edges_and_aliases_mtime(tmp_path):
    module = _module()
    directory = tmp_path / "v2.0"
    paths = _graph(directory)
    aliases = tmp_path / "aliases.csv"
    aliases.write_text("alias,formula\nSodiumSample,Na3V2(PO4)3\n")
    kwargs = {"graph_dir": directory, "aliases_path": aliases}
    first, _, _ = module.graph_v2_retrieve("SodiumSample capacity", **kwargs)
    assert len(first) == 2
    nodes = [json.loads(line) for line in paths["nodes"].read_text().splitlines()]
    for node in nodes:
        if node["_label"] == "Measurement" and node["paper_id"] == "P1":
            node["value"] = 119
    before = paths["nodes"].stat().st_mtime_ns
    paths["nodes"].write_text("\n".join(json.dumps(row) for row in nodes))
    os.utime(paths["nodes"], ns=(before + 1_000_000, before + 1_000_000))
    refreshed, _, _ = module.graph_v2_retrieve("SodiumSample capacity", **kwargs)
    assert any(doc.metadata["value"] == 119 for doc in refreshed)
    before = aliases.stat().st_mtime_ns
    aliases.write_text("alias,formula\nSodiumSample,Na0.67Ni0.33Mn0.67O2\n")
    os.utime(aliases, ns=(before + 1_000_000, before + 1_000_000))
    changed_alias, _, _ = module.graph_v2_retrieve("SodiumSample capacity", **kwargs)
    assert len(changed_alias) == 1 and changed_alias[0].metadata["paper_id"] == "P3"
    edges = [json.loads(line) for line in paths["edges"].read_text().splitlines()]
    before = paths["edges"].stat().st_mtime_ns
    paths["edges"].write_text("\n".join(json.dumps(row) for row in edges if row["relation"] != "SUPPORTED_BY"))
    os.utime(paths["edges"], ns=(before + 1_000_000, before + 1_000_000))
    assert module.graph_v2_retrieve("SodiumSample capacity", **kwargs)[0] == []


def test_sidecar_uses_v2_only_when_configured_and_falls_back_for_missing_directory(tmp_path, monkeypatch):
    import backend.infrastructure.retrieval.graph_retrieval as sidecar

    runtime = RetrievalRuntimeSettings.from_app_settings(AppSettings(_env_file=None, project_root=tmp_path))
    legacy_calls = []

    def legacy(query, **kwargs):
        legacy_calls.append(query)
        return [Document(page_content="Legacy graph evidence")], ["legacy"], []

    monkeypatch.setattr(sidecar, "graph_rag_retrieve", legacy)
    assert "Legacy" in retrieve_graph_context("query", runtime).graph_context
    directory = tmp_path / "data/kg/v2.0"
    runtime_v2 = replace(runtime, graph_v2_dir=directory)
    assert "Legacy" in retrieve_graph_context("query", runtime_v2).graph_context
    _graph(directory)
    payload = retrieve_graph_context("Na3V2(PO4)3 capacity", runtime_v2)
    assert payload and "118" in payload.graph_context and "Cathode study P1" in payload.graph_context
    assert legacy_calls == ["query", "query"]
    assert retrieve_graph_context("Na99XeO99 capacity", runtime_v2) is None
    assert len(legacy_calls) == 2  # existing v2 directory with no match must not mix datasets


def _adversarial_graph(directory: Path):
    builder = KnowledgeGraphBuilder()
    # Place short Na-only mentions and a voltage measurement before the requested NVP
    # capacities, as in the real preview graph. File order must not override intent.
    for paper, mention, formula, prop, value, unit in (
        ("P_BAD1", "Na1", "Na1", "specific_capacity", 200, "mAh/g"),
        ("P_BAD2", "Na1", "Na1", "specific_capacity", 190, "mAh/g"),
        ("P_NVP", "NVP", "Na3V2(PO4)3", "average_voltage", 3.4, "V"),
        ("P_NVP", "NVP", "Na3V2(PO4)3", "specific_capacity", 118, "mAh/g"),
        ("P_NVP2", "NVP", "Na3V2(PO4)3", "specific_capacity", 95, "mAh/g"),
        ("P_NVP2", "NVP", "Na3V2(PO4)3", "capacity_retention", 90, "%"),
    ):
        builder.add_measurement(MeasurementRecord(
            paper_id=paper, material_mention=mention, formula=formula, property=prop,
            value=value, unit=unit, grounding_status="pass", chunk_id=f"{paper}-{prop}",
            evidence_quote=f"{mention}: {prop} is {value} {unit}.",
        ))
        builder.add_publication(paper, title=f"Study {paper}")
    return write_graph_files(builder.graph, directory)


def test_complete_formula_does_not_match_short_na_mentions_or_return_voltage_first(tmp_path):
    directory = tmp_path / "adversarial"
    _adversarial_graph(directory)
    documents, entities, _ = _module().graph_v2_retrieve(
        "Na3V2(PO4)3 capacity", graph_dir=directory, top_k=1,
    )
    assert len(documents) == 1
    assert documents[0].metadata["paper_id"] == "P_NVP"
    assert documents[0].metadata["property"] == "specific_capacity"
    assert documents[0].metadata["value"] == 118
    assert all("Na1" not in entity for entity in entities)


def test_alias_formula_matching_is_equally_strict(tmp_path):
    directory = tmp_path / "adversarial"
    _adversarial_graph(directory)
    aliases = tmp_path / "aliases.csv"
    aliases.write_text("alias,formula\nNVP,Na3V2(PO4)3\n")
    documents, _, _ = _module().graph_v2_retrieve(
        "NVP specific capacity", graph_dir=directory, aliases_path=aliases, top_k=5,
    )
    assert {doc.metadata["paper_id"] for doc in documents} == {"P_NVP", "P_NVP2"}
    assert all(doc.metadata["property"] == "specific_capacity" for doc in documents)


def test_unknown_full_formula_never_falls_back_to_short_mention_or_publication(tmp_path):
    directory = tmp_path / "adversarial"
    _adversarial_graph(directory)
    assert _module().graph_v2_retrieve("Na99XeO99 capacity", graph_dir=directory)[0] == []
    assert _module().graph_v2_retrieve("Study P_NVP Na99XeO99 capacity", graph_dir=directory)[0] == []


def test_retention_intent_does_not_select_specific_capacity(tmp_path):
    directory = tmp_path / "adversarial"
    _adversarial_graph(directory)
    documents, _, _ = _module().graph_v2_retrieve("Na3V2(PO4)3 capacity retention", graph_dir=directory, top_k=1)
    assert len(documents) == 1
    assert documents[0].metadata["property"] == "capacity_retention"
    assert documents[0].metadata["value"] == 90


def test_family_query_still_retrieves_supported_measurements(tmp_path):
    directory = tmp_path / "v2.0"
    _graph(directory)
    documents, _, _ = _module().graph_v2_retrieve("layered oxide capacity", graph_dir=directory)
    assert len(documents) == 1 and documents[0].metadata["paper_id"] == "P3"


def test_requested_property_absent_returns_no_unrelated_measurement(tmp_path):
    directory = tmp_path / "adversarial"
    _adversarial_graph(directory)
    assert _module().graph_v2_retrieve("Na1 average voltage", graph_dir=directory)[0] == []


def test_opt_in_figure_sidecar_retrieves_low_confidence_evidence_without_graph_mutation(tmp_path):
    directory = tmp_path / "v2.0"
    paths = _graph(directory)
    before = {name: path.read_bytes() for name, path in paths.items()}
    sidecar = tmp_path / "figures.jsonl"
    image = tmp_path / "cv.png"
    image.write_bytes(b"synthetic-image-content")
    sidecar.write_text(json.dumps({
        "paper_id": "P1", "figure_id": "Fig. 3",
        "image_path": str(image), "image_sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
        "caption": "Fig. 3. Na3V2(PO4)3 cyclic voltammetry curves.",
        "description": {"figure_type": "cv", "reading_confidence": "high",
                        "observations": [{"text": "Peak near 3.4 V", "value": 3.4, "unit": "V"}]},
        "model": "fixture-vlm", "prompt_version": "figure_v1",
    }) + "\n", encoding="utf-8")
    module = _module()
    assert all(doc.metadata["modality"] != "figure" for doc in module.graph_v2_retrieve(
        "Na3V2(PO4)3 cyclic voltammetry", graph_dir=directory, top_k=1,
    )[0])
    documents, _, _ = module.graph_v2_retrieve(
        "Na3V2(PO4)3 cyclic voltammetry", graph_dir=directory,
        figure_evidence_path=sidecar, top_k=1,
    )
    assert len(documents) == 1 and documents[0].metadata["modality"] == "figure"
    figure = documents[0]
    assert figure.metadata["reading_confidence"] == "low"
    assert figure.metadata["source_name"] == "Cathode study P1"
    assert figure.metadata["doi"] == "10.1234/P1"
    assert figure.metadata["evidence_quote"] == "Fig. 3. Na3V2(PO4)3 cyclic voltammetry curves."
    assert "Cathode study P1" in figure.page_content
    numeric, _, _ = module.graph_v2_retrieve(
        "Na3V2(PO4)3 capacity", graph_dir=directory, figure_evidence_path=sidecar, top_k=1,
    )
    assert numeric[0].metadata["modality"] == "graph_context"
    assert numeric[0].metadata["value"] == 118
    runtime = RetrievalRuntimeSettings.from_app_settings(AppSettings(
        _env_file=None, project_root=tmp_path, graph_v2_dir=directory,
        figure_evidence_path=sidecar, graph_retrieval_top_k=1,
    ))
    payload = retrieve_graph_context("Na3V2(PO4)3 cyclic voltammetry", runtime)
    assert payload and payload.evidence_documents[0].metadata["modality"] == "figure"
    assert payload.evidence_documents[0].metadata["image_integrity_status"] == "sha256_verified"
    assert "reading_confidence=low" in payload.graph_context
    assert {name: path.read_bytes() for name, path in paths.items()} == before
    image.unlink()
    fallback, _, _ = module.graph_v2_retrieve(
        "Na3V2(PO4)3 capacity", graph_dir=directory, figure_evidence_path=sidecar,
    )
    assert len(fallback) == 2 and all(doc.metadata["modality"] == "graph_context" for doc in fallback)
    assert {name: path.read_bytes() for name, path in paths.items()} == before


@pytest.mark.parametrize("contents", [None, "", "{broken}\n"])
def test_missing_empty_invalid_figure_sidecar_keeps_measurement_retrieval(tmp_path, contents):
    directory = tmp_path / "v2.0"
    _graph(directory)
    sidecar = tmp_path / "figures.jsonl"
    if contents is not None:
        sidecar.write_text(contents, encoding="utf-8")
    documents, entities, _ = _module().graph_v2_retrieve(
        "Na3V2(PO4)3 capacity", graph_dir=directory, figure_evidence_path=sidecar,
    )
    assert len(documents) == 2 and entities
    assert all(doc.metadata["modality"] == "graph_context" for doc in documents)
