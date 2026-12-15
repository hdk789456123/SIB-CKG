from __future__ import annotations

import asyncio
import json
import sqlite3

import pytest

from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder
from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.client import CacheOnlyClient, parse_extraction
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.ingestion.llm_extraction.provenance import sample_key
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches, route_paper
from backend.infrastructure.ingestion.llm_extraction.runner import (
    ExtractionRunner,
    PaperInput,
    build_user_prompt,
    load_prompt,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    MaterialObservationRecord,
    MeasurementRecord,
)

QUOTE = "Sample-A delivers 130 mAh/g at 1 C."
PAPER = PaperInput("P900", f"# Results\n\n{QUOTE}\n")


def _replay(tmp_path, payload, *, run_id="fixture"):
    settings = ExtractionSettings(
        _env_file=None, model="fixture", prompt_version="extract_v2", batch_char_budget=2000,
    )
    routing = route_paper(PAPER.paper_id, PAPER.markdown)
    cache = ResponseCache(tmp_path / f"{run_id}.sqlite3")
    system = load_prompt(settings.prompt_version)
    for batch in pack_batches(PAPER.paper_id, routing.chunks, char_budget=settings.batch_char_budget):
        cache.put(
            cache_key(settings.model, settings.prompt_version, system, build_user_prompt(routing.context, batch)),
            payload if isinstance(payload, str) else json.dumps(payload), {},
            model=settings.model, prompt_version=settings.prompt_version,
        )
    runner = ExtractionRunner(CacheOnlyClient(), settings, cache=cache, run_id=run_id)
    try:
        [result] = asyncio.run(runner.run([PAPER]))
    finally:
        cache.close()
    return result, runner.stats


def _material_payload(**changes):
    material = {"mention": "Sample-A", "formula": "Na3V2(PO4)3", "dopants": [], "evidence_quote": QUOTE}
    material.update(changes)
    return {"materials": [material], "measurements": []}


def test_sample_keys_preserve_variant_punctuation_case_and_paper_identity():
    assert sample_key("P1", "Sample-A") != sample_key("P1", "SampleA")
    assert sample_key("P1", "Sample-A") != sample_key("P1", "sample-A")
    assert sample_key("P1", "Sample-A") != sample_key("P2", "Sample-A")
    assert sample_key("P1", " Sample-A \n B ") == sample_key("P1", "Sample-A B")
    assert sample_key("P1", " \n\t ") == sample_key("", "Sample-A") == ""


def test_r4b_measurement_associations_do_not_merge_label_variants_or_empty_labels():
    builder = KnowledgeGraphBuilder(graph_version="v2.1-r4b-provenance")
    for mention in ("Sample-A", "SampleA", ""):
        builder.add_measurement(MeasurementRecord(
            paper_id="P1", material_mention=mention, formula="Na3V2(PO4)3",
            property="specific_capacity", value=130, unit="mAh/g", grounding_status="pass",
        ))
        builder.add_material_observation(MaterialObservationRecord(
            observation_id=f"obs-{mention}", paper_id="P1", mention=mention,
            sample_key=sample_key("P1", mention), formula="Na3V2(PO4)3",
            source_match_status="not_found",
        ))
    measurements = [node for node in builder.graph.nodes.values() if node["_label"] == "Measurement"]
    assert len(measurements) == 3
    associations = [(source, target) for source, relation, target in builder.graph.edges
                    if relation == "ASSOCIATED_WITH_MEASUREMENT"]
    assert len(associations) == 2
    assert not any(source == "MaterialObservation:obs-" for source, _ in associations)
    for source, target in associations:
        assert builder.graph.nodes[source]["sample_key"] == builder.graph.nodes[target]["sample_key"]


def test_observation_ids_track_payload_but_are_stable_across_runs(tmp_path):
    first, _ = _replay(tmp_path, _material_payload(), run_id="first")
    second, _ = _replay(tmp_path, _material_payload(), run_id="second")
    changed, _ = _replay(tmp_path, _material_payload(dopants=["Mg"]), run_id="changed")
    original = first.material_observations[0]
    assert original.observation_id == second.material_observations[0].observation_id
    assert original.observation_id != changed.material_observations[0].observation_id
    assert original.extraction_run_id != second.material_observations[0].extraction_run_id
    assert original.source_match_status == "unique_exact"
    assert original.source_chunk_id in original.input_chunk_ids
    assert original.claim_status == "candidate_only"
    assert original.dopant_support_status == "not_assessed"


def test_material_with_no_dopants_does_not_become_an_undoped_control(tmp_path):
    result, stats = _replay(tmp_path, _material_payload())
    assert len(result.material_observations) == 1
    assert result.control_observations == []
    assert stats.cache_hits == 1 and stats.api_calls == 0


@pytest.mark.parametrize(("payload", "invalid_items"), [
    ("not-json", 0),
    ({"materials": [{"mention": None}], "measurements": []}, 1),
])
def test_invalid_cached_responses_are_failed_and_not_counted_as_valid_hits(tmp_path, payload, invalid_items):
    result, stats = _replay(tmp_path, payload)
    assert result.materials == result.measurements == []
    assert stats.cache_hits == 0
    assert stats.cache_invalid == 1
    assert stats.invalid_items == invalid_items
    assert stats.failed_batches == 1
    assert stats.failed_papers[0]["paper_id"] == "P900"
    assert stats.errors
    assert stats.api_calls == 0


def test_cached_response_retains_item_errors_when_other_items_are_valid(tmp_path):
    payload = _material_payload()
    payload["materials"].append({"mention": None})
    result, stats = _replay(tmp_path, payload)
    assert len(result.material_observations) == 1
    assert stats.cache_hits == 1 and stats.invalid_items == 1
    assert stats.errors and stats.failed_papers == []


@pytest.mark.parametrize("controls", [None, {}, "explicit_undoped", 3])
def test_controls_must_be_an_array_when_present(controls):
    with pytest.raises(ValueError, match="controls must be an array"):
        parse_extraction(json.dumps({"materials": [], "measurements": [], "controls": controls}))


@pytest.mark.parametrize("control", [
    {"mention": "pristine Sample-A", "evidence_quote": "pristine Sample-A was tested"},
    {"mention": "Sample-A", "control_type": "unknown"},
])
def test_missing_or_unknown_control_type_cannot_create_an_undoped_control(control):
    parsed = parse_extraction(json.dumps({"materials": [], "measurements": [], "controls": [control]}))
    assert parsed.extraction.controls == []
    assert parsed.invalid_items == 1 and parsed.errors


def test_read_only_cache_does_not_create_missing_database(tmp_path):
    missing = tmp_path / "missing" / "responses.sqlite3"
    with pytest.raises(sqlite3.OperationalError):
        ResponseCache(missing, read_only=True)
    assert not missing.parent.exists()


def test_read_only_cache_reads_without_allowing_or_performing_writes(tmp_path):
    path = tmp_path / "responses.sqlite3"
    writable = ResponseCache(path)
    writable.put("fixture", "{}", {}, model="fixture", prompt_version="extract_v2")
    writable.close()
    before = path.read_bytes()
    readonly = ResponseCache(path, read_only=True)
    try:
        assert readonly.get("fixture") == ("{}", {})
        with pytest.raises(RuntimeError, match="read-only"):
            readonly.put("new", "{}", {}, model="fixture", prompt_version="extract_v2")
    finally:
        readonly.close()
    assert path.read_bytes() == before
