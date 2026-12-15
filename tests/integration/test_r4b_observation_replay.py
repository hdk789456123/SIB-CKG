from __future__ import annotations

import hashlib
import json

import pytest

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.client import (
    CacheOnlyClient,
    OpenAICompatibleBackend,
)
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches, route_paper
from backend.infrastructure.ingestion.llm_extraction.runner import build_user_prompt, load_prompt
from scripts import audit_r4b_observation_replay as script


def test_replay_uses_original_batch_parameters_preserves_inputs_and_records_hashes(tmp_path, monkeypatch):
    source = tmp_path / "selected_run"
    original = tmp_path / "original_run"
    source.mkdir()
    original.mkdir()
    original_manifest = {
        "model": "original-fixture-model", "prompt_version": "extract_v2",
        "runtime": {"batch_char_budget": 2000}, "modalities": ["text"],
    }
    (original / "manifest.json").write_text(json.dumps(original_manifest))
    (source / "manifest.json").write_text(json.dumps({
        "paper_ids": ["P900"], "paper_sources": {"P900": str(original)},
    }))
    legacy = {"paper_id": "P900", "mention": "Sample-A", "formula": "Na3V2(PO4)3",
              "dopants": "", "evidence_quote": "legacy quote", "source": "legacy"}
    (source / "materials.jsonl").write_text(json.dumps(legacy) + "\n")
    markdown_dir = tmp_path / "data/processed/mineru/P900_fixture"
    markdown_dir.mkdir(parents=True)
    markdown = "# Results\n\n" + "\n\n".join(
        f"Sample-{name} delivers {value} mAh/g at 1 C. " + "The electrode was measured repeatedly. " * 28
        for name, value in (("A", 130), ("B", 120))
    )
    markdown_path = markdown_dir / "full.md"
    markdown_path.write_text(markdown)
    title = "Fixture source title"
    routing = route_paper("P900", markdown, title=title)
    batches = pack_batches("P900", routing.chunks, char_budget=2000)
    assert len(batches) == 2
    assert len(pack_batches("P900", routing.chunks, char_budget=6000)) == 1
    cache_path = tmp_path / "responses.sqlite3"
    system = load_prompt("extract_v2")
    cache = ResponseCache(cache_path)
    expected_keys = []
    for index, batch in enumerate(batches):
        key = cache_key("original-fixture-model", "extract_v2", system, build_user_prompt(routing.context, batch))
        expected_keys.append(key)
        response = {"materials": [{"mention": f"Sample-{index}", "dopants": [],
                                   "evidence_quote": batch.chunks[0].text}], "measurements": []}
        cache.put(key, json.dumps(response), {}, model="original-fixture-model", prompt_version="extract_v2")
    cache.close()
    protected = [source / "manifest.json", source / "materials.jsonl", original / "manifest.json",
                 markdown_path, cache_path]
    before = {path: path.read_bytes() for path in protected}
    monkeypatch.setattr(script, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(script, "_titles", lambda: {"P900": title})
    monkeypatch.setattr(script, "_implementation_fingerprint", lambda: "fixture-implementation-sha256")
    monkeypatch.setenv("EXTRACTION_CACHE_PATH", str(cache_path))
    monkeypatch.setenv("EXTRACTION_MODEL", "current-model-must-not-be-used")
    monkeypatch.setenv("EXTRACTION_PROMPT_VERSION", "extract_v3")
    monkeypatch.setenv("EXTRACTION_BATCH_CHARS", "6000")

    async def forbidden(*args, **kwargs):
        pytest.fail("all fixture batches are cached; replay must not call a backend")

    def forbidden_network(*args, **kwargs):
        pytest.fail("offline observation replay must not construct a network backend")

    monkeypatch.setattr(CacheOnlyClient, "extract", forbidden)
    monkeypatch.setattr(OpenAICompatibleBackend, "__init__", forbidden_network)
    output = tmp_path / "audit-output"
    assert script.main(["--source-run", str(source), "--output-dir", str(output)]) == 0
    assert all(path.read_bytes() == content for path, content in before.items())
    report = json.loads((output / "audit.json").read_text())
    assert report["cache_batches"] == report["cache_hits"] == 2
    assert report["missing_or_invalid_cache_batches"] == report["api_calls"] == 0
    assert report["recommendation_ready"] is False
    assert report["cache_replay_control_observations"] == 0
    assert report["cache_sha256_before"] == report["cache_sha256_after"]
    assert report["implementation_sha256"] == "fixture-implementation-sha256"
    assert report["input_snapshot_sha256"] == hashlib.sha256((output / "input_snapshot.jsonl").read_bytes()).hexdigest()
    [snapshot] = [json.loads(line) for line in (output / "input_snapshot.jsonl").read_text().splitlines()]
    assert snapshot["runtime_from_source"] is True
    assert snapshot["replay_config"]["batch_char_budget"] == 2000
    assert snapshot["cache_keys"] == expected_keys
    assert snapshot["markdown_sha256"] == hashlib.sha256(before[markdown_path]).hexdigest()
    assert snapshot["source_manifest_sha256"] == hashlib.sha256(before[original / "manifest.json"]).hexdigest()
    assert snapshot["system_prompt_sha256"] == hashlib.sha256(system.encode()).hexdigest()
    legacy_rows = [json.loads(line) for line in (output / "legacy_material_observations.jsonl").read_text().splitlines()]
    assert legacy_rows[0]["claim_status"] == "legacy_unverified"
    assert legacy_rows[0]["source_match_status"] == "unavailable_legacy"
