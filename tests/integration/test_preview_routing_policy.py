from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache
from scripts import audit_routing_footprint as footprint
from scripts import preview_routing_policy as preview


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def source(tmp_path, monkeypatch):
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    prompt = prompts / "extract_v2.md"
    prompt.write_text("Extract supported measurements.")
    monkeypatch.setattr(footprint, "PROMPT_DIR", prompts)
    monkeypatch.setattr(preview, "load_prompt", lambda _: prompt.read_text())
    text = tmp_path / "full.md"
    text.write_text("# Abstract\n\nNVP gives 107 mA h g<sup>-1</sup>.\n\n# References\n\nReference.")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"paper_ids": ["P1"], "model": "fixture", "prompt_version": "extract_v2",
                                    "modalities": ["text", "table", "caption"]}))
    snapshot = tmp_path / "snapshot.jsonl"
    snapshot.write_text(json.dumps({
        "paper_id": "P1", "markdown_path": str(text), "markdown_sha256": _sha(text), "title": "Study",
        "source_manifest": str(manifest), "source_manifest_sha256": _sha(manifest),
        "system_prompt_sha256": _sha(prompt), "runtime_from_source": False,
        "replay_config": {"model": "fixture", "prompt_version": "extract_v2", "batch_char_budget": 6000,
                          "modalities": ["text", "table", "caption"]}, "cache_keys": [],
    }) + "\n")
    cache = tmp_path / "cache.sqlite3"
    ResponseCache(cache).close()
    return snapshot, cache, text


@pytest.mark.parametrize(("policy", "batches"), [("legacy_v1", 0), ("section_aware_v2", 0), ("section_units_v3", 1)])
def test_explicit_policy_preview_is_read_only_and_no_api(source, monkeypatch, policy, batches):
    from backend.infrastructure.ingestion.llm_extraction import client

    def forbidden(*args, **kwargs):
        raise AssertionError("must not construct API client")

    monkeypatch.setattr(client.OpenAICompatibleBackend, "__init__", forbidden)
    snapshot, cache, _ = source
    before = _sha(cache)
    report, papers, requests = preview.preview(snapshot, _sha(snapshot), cache, policy, 1)
    assert report["candidate_batches"] == batches and report["api_calls"] == 0
    assert _sha(cache) == before and report["legacy_snapshot_verified"]
    assert report["extraction_data_repaired"] is False and report["quality_certified"] is False
    assert papers[0]["unit_replacement_offset_basis"] == "section_filtered_text"
    if batches:
        assert requests[0]["cache_status"] == "missing"
        assert requests[0]["execution_status"] == "not_submitted"
        assert papers[0]["unit_replacements"][0]["replacement"] == "mAh/g"


def test_new_request_becomes_cache_available_only_after_explicit_cache_write(source):
    snapshot, cache, _ = source
    _, _, requests = preview.preview(snapshot, _sha(snapshot), cache, "section_units_v3", 1)
    writer = ResponseCache(cache)
    writer.put(requests[0]["cache_key"], "{}", {}, model="fixture", prompt_version="extract_v2")
    writer.close()
    report, _, requests = preview.preview(snapshot, _sha(snapshot), cache, "section_units_v3", 1)
    assert report["candidate_cache_hits"] == 1 and report["candidate_cache_misses"] == 0
    assert requests[0]["execution_status"] == "not_submitted"


def test_cli_publishes_explicit_version_plan_once(source, tmp_path):
    snapshot, cache, _ = source
    output = tmp_path / "preview"
    args = ["--snapshot", str(snapshot), "--snapshot-sha256", _sha(snapshot), "--cache", str(cache),
            "--policy", "section_units_v3", "--expected-papers", "1", "--out-dir", str(output)]
    assert preview.main(args) == 0
    report = json.loads((output / "report.json").read_text())
    assert report["policy"] == "section_units_v3" and report["candidate_cache_misses"] == 1
    original = (output / "report.json").read_bytes()
    with pytest.raises(SystemExit) as error:
        preview.main(args)
    assert error.value.code == 2 and (output / "report.json").read_bytes() == original


def test_invalid_snapshot_fails_without_creating_output(source, tmp_path):
    snapshot, cache, _ = source
    output = tmp_path / "invalid"
    with pytest.raises(SystemExit) as error:
        preview.main(["--snapshot", str(snapshot), "--snapshot-sha256", "0" * 64, "--cache", str(cache),
                      "--policy", "section_units_v3", "--expected-papers", "1", "--out-dir", str(output)])
    assert error.value.code == 2 and not output.exists()


def test_policy_is_required_and_unknown_policy_rejected(source):
    snapshot, cache, _ = source
    with pytest.raises(ValueError, match="unknown routing policy"):
        preview.preview(snapshot, _sha(snapshot), cache, "automatic", 1)
    with pytest.raises(SystemExit):
        preview.main(["--snapshot", str(snapshot), "--snapshot-sha256", _sha(snapshot), "--cache", str(cache),
                      "--out-dir", "unused"])


def test_failed_publication_removes_staging_and_leaves_no_success_output(source, tmp_path, monkeypatch):
    snapshot, cache, _ = source
    report, papers, requests = preview.preview(snapshot, _sha(snapshot), cache, "section_units_v3", 1)
    output = tmp_path / "failed"

    def fail(*args):
        raise OSError("synthetic publish failure")

    monkeypatch.setattr(preview, "_rename_new_directory", fail)
    with pytest.raises(OSError):
        preview.publish(output, report, papers, requests)
    assert not output.exists() and not list(tmp_path.glob(".failed-*"))
