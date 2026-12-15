from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches, route_paper
from backend.infrastructure.ingestion.llm_extraction.runner import build_user_prompt
from scripts import audit_routing_footprint as audit


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    (prompts / "extract_v2.md").write_text("Extract supported data.\n")
    monkeypatch.setattr(audit, "PROMPT_DIR", prompts)
    markdown = tmp_path / "full.md"
    markdown.write_text(
        "# Study\n\nBackground without any quantities.\n\n"
        "NVP delivers 118 mAh/g at 1C after 100 cycles.\n\n"
        "At 5C, NVP retains a specific capacity of 92 mAh/g.\n\n"
        "# References\n\nExcluded reference mentions 900 mAh/g.\n"
    )
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "paper_ids": ["P1"], "model": "fixture", "prompt_version": "extract_v2",
        "modalities": ["text", "table", "caption"],
    }))
    config = {"model": "fixture", "prompt_version": "extract_v2", "batch_char_budget": 55,
              "modalities": ["text", "table", "caption"]}
    routed = route_paper("P1", markdown.read_text(), title="Study")
    batches = pack_batches("P1", routed.chunks, char_budget=55)
    assert len(batches) == 2
    cache_path = tmp_path / "cache.sqlite3"
    cache = ResponseCache(cache_path)
    keys = []
    for i, batch in enumerate(batches):
        key = cache_key("fixture", "extract_v2", (prompts / "extract_v2.md").read_text(), build_user_prompt(routed.context, batch))
        keys.append(key)
        cache.put(key, "{}", {"prompt_tokens": 11 + i, "completion_tokens": 5}, model="fixture", prompt_version="extract_v2")
    cache.close()
    row = {
        "paper_id": "P1", "markdown_path": str(markdown), "markdown_sha256": _sha(markdown), "title": "Study",
        "source_manifest": str(manifest), "source_manifest_sha256": _sha(manifest),
        "system_prompt_sha256": _sha(prompts / "extract_v2.md"), "replay_config": config,
        "runtime_from_source": False, "cache_keys": keys,
    }
    snapshot = tmp_path / "snapshot.jsonl"
    snapshot.write_text(json.dumps(row) + "\n")
    return snapshot, cache_path, row, markdown, manifest


def _analyze(inputs):
    snapshot, cache, *_ = inputs
    return audit.analyze(snapshot, _sha(snapshot), cache, 1)


def test_counts_include_repeated_prompt_context_and_do_not_claim_token_savings(inputs):
    snapshot, cache, *_ = inputs
    before = _sha(cache)
    report, papers, batches = _analyze(inputs)
    assert len(papers) == 1 and len(batches) == 2
    totals = report["totals"]
    assert totals["input_payload_chars"] == sum(b["system_prompt_chars"] + b["user_prompt_chars"] for b in batches)
    assert totals["input_payload_chars"] == totals["routed_chars"] + totals["prompt_overhead_chars"]
    assert totals["context_wrapper_chars"] > 0 and totals["system_prompt_chars"] == 48
    assert totals["routed_character_fraction"] == totals["routed_chars"] / totals["router_body_chars"]
    assert report["unique_cache_usage"]["prompt_tokens_recorded"] == 23
    assert report["unique_cache_usage"]["completion_tokens_recorded"] == 10
    assert report["actual_provider_token_savings"] is None and report["cost_savings_cny"] is None
    assert report["full_text_baseline_run"] is False and report["api_calls_during_audit"] == 0
    assert report["custom_scale"] is True and _sha(cache) == before
    assert report["source_sha256"][str(snapshot)] == _sha(snapshot)


@pytest.mark.parametrize("field", ["markdown_sha256", "source_manifest_sha256", "system_prompt_sha256"])
def test_rejects_mismatched_source_hash(inputs, field):
    snapshot, _, row, *_ = inputs
    row[field] = "0" * 64
    snapshot.write_text(json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="SHA mismatch"):
        _analyze(inputs)


def test_rejects_wrong_snapshot_hash_and_scale(inputs):
    snapshot, cache, *_ = inputs
    with pytest.raises(ValueError, match="SHA mismatch"):
        audit.analyze(snapshot, "0" * 64, cache, 1)
    with pytest.raises(ValueError, match="count/identity"):
        audit.analyze(snapshot, _sha(snapshot), cache, 1934)


def test_rejects_duplicate_paper_and_wrong_reconstructed_keys(inputs):
    snapshot, cache, row, *_ = inputs
    snapshot.write_text((json.dumps(row) + "\n") * 2)
    with pytest.raises(ValueError, match="count/identity"):
        audit.analyze(snapshot, _sha(snapshot), cache, 2)
    row["cache_keys"] = list(reversed(row["cache_keys"]))
    snapshot.write_text(json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="reconstructed cache keys"):
        _analyze(inputs)


@pytest.mark.parametrize("usage", [{"prompt_tokens": True}, {"completion_tokens": -1}, {"prompt_tokens": 1.5}])
def test_rejects_invalid_cached_usage(inputs, usage):
    _, cache, row, *_ = inputs
    with sqlite3.connect(cache) as connection:
        connection.execute("UPDATE responses SET usage=? WHERE key=?", (json.dumps(usage), row["cache_keys"][0]))
    with pytest.raises(ValueError, match="invalid cached"):
        _analyze(inputs)


def test_missing_usage_is_reported_as_unknown_not_zero(inputs):
    _, cache, row, *_ = inputs
    with sqlite3.connect(cache) as connection:
        connection.execute("UPDATE responses SET usage='{}' WHERE key=?", (row["cache_keys"][0],))
    report, _, _ = _analyze(inputs)
    assert report["unique_cache_usage"] == {
        "prompt_tokens_recorded": 12, "completion_tokens_recorded": 5,
        "keys_missing_prompt_usage": 1, "keys_missing_completion_usage": 1,
    }


def test_missing_cache_key_is_fatal(inputs):
    _, cache, row, *_ = inputs
    with sqlite3.connect(cache) as connection:
        connection.execute("DELETE FROM responses WHERE key=?", (row["cache_keys"][0],))
    with pytest.raises(ValueError, match="cache missing"):
        _analyze(inputs)


def test_explicit_manifest_budget_cannot_be_silently_replaced(inputs):
    snapshot, _, row, _, manifest = inputs
    value = json.loads(manifest.read_text())
    value["runtime"] = {"batch_char_budget": 999}
    manifest.write_text(json.dumps(value))
    row["source_manifest_sha256"] = _sha(manifest)
    snapshot.write_text(json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="budget mismatch"):
        _analyze(inputs)


@pytest.mark.parametrize("case", ["float_budget", "origin_flag"])
def test_runtime_origin_is_verified_against_source_manifest(inputs, case):
    snapshot, _, row, _, manifest = inputs
    value = json.loads(manifest.read_text())
    value["runtime"] = {"batch_char_budget": 55.0 if case == "float_budget" else 55}
    manifest.write_text(json.dumps(value))
    row["source_manifest_sha256"] = _sha(manifest)
    snapshot.write_text(json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="budget mismatch|origin flag mismatch"):
        _analyze(inputs)


def test_concurrent_source_change_prevents_completed_report(inputs, monkeypatch):
    _, _, _, markdown, _ = inputs
    original = audit.route_paper

    def changing(*args, **kwargs):
        result = original(*args, **kwargs)
        markdown.write_text(markdown.read_text() + " changed")
        return result

    monkeypatch.setattr(audit, "route_paper", changing)
    with pytest.raises(ValueError, match="inputs changed"):
        _analyze(inputs)


def test_publish_never_replaces_existing_or_symlink_directory(inputs, tmp_path):
    report, papers, batches = _analyze(inputs)
    output = tmp_path / "output"
    audit.publish(output, report, papers, batches)
    assert json.loads((output / "report.json").read_text())["papers"] == 1
    with pytest.raises(FileExistsError):
        audit.publish(output, report, papers, batches)
    alias = tmp_path / "alias"
    alias.symlink_to(output, target_is_directory=True)
    with pytest.raises(FileExistsError):
        audit.publish(alias, report, papers, batches)


def test_cli_rejects_invalid_input_without_success_artifacts(inputs, tmp_path):
    snapshot, cache, *_ = inputs
    output = tmp_path / "cli-output"
    with pytest.raises(SystemExit) as error:
        audit.main(["--snapshot", str(snapshot), "--snapshot-sha256", "0" * 64, "--cache", str(cache),
                    "--expected-papers", "1", "--out-dir", str(output)])
    assert error.value.code == 2 and not output.exists()
