from __future__ import annotations

import argparse
import json

import pytest

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches, route_paper
from backend.infrastructure.ingestion.llm_extraction.runner import (
    POSTPROCESS_VERSION,
    build_user_prompt,
    load_prompt,
)
from scripts import extract_llm


@pytest.mark.parametrize("cached", [True, False])
def test_cache_only_cli_reprocesses_hits_and_marks_misses_without_credentials_or_network(
    tmp_path, monkeypatch, cached
):
    monkeypatch.setattr(extract_llm, "PROJECT_ROOT", tmp_path)
    # Keep the actual implementation fingerprint while writing only fixture outputs.
    monkeypatch.setattr(extract_llm, "_implementation_fingerprint", lambda: "fixture-code-sha256")
    monkeypatch.setattr(extract_llm, "_git_commit", lambda: "fixture")
    cache_path = tmp_path / "teacher.sqlite3"
    monkeypatch.setenv("EXTRACTION_MODEL", "fixture-teacher")
    monkeypatch.setenv("EXTRACTION_PROMPT_VERSION", "extract_v2")
    monkeypatch.setenv("EXTRACTION_CACHE_PATH", str(cache_path))
    monkeypatch.setenv("EXTRACTION_BATCH_CHARS", "100000")
    for key in ("OPENAI_API_KEY", "EXTRACTION_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    directory = tmp_path / "data/processed/mineru/P900_fixture"
    directory.mkdir(parents=True)
    (directory / "full.md").write_text("# Results\n\nNVP delivers 130 mAh/g at 1 C.\n")
    title_dir = tmp_path / "outputs/paper/tables"
    title_dir.mkdir(parents=True)
    (title_dir / "literature_master.csv").write_text("paper_id,title\nP900,Fixture teacher title\n")
    old_test = tmp_path / "outputs/runs/old_r2_test_C_routed/manifest.json"
    old_test.parent.mkdir(parents=True)
    old_test.write_text('{"preserved": true}')
    old_bytes = old_test.read_bytes()
    settings = ExtractionSettings(_env_file=None)
    assert not settings.api_key
    papers = extract_llm.resolve_papers(argparse.Namespace(
        paper=["P900"], gold_split=None, all_mineru=False, limit=0
    ))
    cache = ResponseCache(cache_path)
    if cached:
        routing = route_paper("P900", papers[0].markdown, title=papers[0].title)
        system = load_prompt(settings.prompt_version)
        response = json.dumps({"materials": [], "measurements": [{
            "material_mention": "NVP", "property": "specific_capacity", "value": 130,
            "unit": "mAh/g", "evidence_quote": "NVP delivers 130 mAh/g at 1 C.",
            "conditions": {"c_rate": 1}, "modality": "text",
        }]})
        for batch in pack_batches("P900", routing.chunks, char_budget=settings.batch_char_budget):
            cache.put(cache_key(settings.model, settings.prompt_version, system, build_user_prompt(routing.context, batch)),
                      response, {}, model=settings.model, prompt_version=settings.prompt_version)
    cache.close()

    def forbidden(*args, **kwargs):
        pytest.fail("cache-only mode must never construct a network backend or sleep/retry")

    monkeypatch.setattr(extract_llm, "OpenAICompatibleBackend", forbidden)
    monkeypatch.setattr(extract_llm.asyncio, "sleep", forbidden)
    assert extract_llm.main(["--cache-only", "--paper", "P900", "--run-name", "offline_preview"]) == 0
    [manifest_path] = list((tmp_path / "outputs/runs").glob("*_offline_preview/manifest.json"))
    manifest = json.loads(manifest_path.read_text())
    assert manifest["cache_only"] is True
    assert manifest["postprocess_version"] == POSTPROCESS_VERSION
    assert manifest["implementation_sha256"] == "fixture-code-sha256"
    assert manifest["api_calls"] == 0 and manifest["cost_cny"] == 0
    assert manifest["failed_batches"] == (0 if cached else 1)
    assert manifest["cache_hits"] == int(cached)
    if cached:
        assert manifest["failed_papers"] == []
    else:
        assert manifest["failed_papers"][0]["paper_id"] == "P900"
    predictions = (manifest_path.parent / "predictions_grounded.jsonl").read_text().splitlines()
    assert len(predictions) == int(cached)
    if cached:
        record = json.loads(predictions[0])
        assert record["value"] == 130 and record["c_rate"] == 1
    else:
        assert "CacheMissError" in manifest["errors_sample"][0]
    assert old_test.read_bytes() == old_bytes


def test_cache_only_and_no_cache_flags_are_mutually_exclusive():
    with pytest.raises(SystemExit) as raised:
        extract_llm.main(["--cache-only", "--no-cache"])
    assert raised.value.code == 2
