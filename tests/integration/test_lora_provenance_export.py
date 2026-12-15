"""Real local-cache export fixtures; no model calls or training."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches, route_paper
from backend.infrastructure.ingestion.llm_extraction.runner import (
    PaperInput,
    build_user_prompt,
    load_prompt,
)
from scripts import extract_llm, prepare_lora_data


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _prime(cache, settings, paper, budget):
    routing = route_paper(paper.paper_id, paper.markdown, title=paper.title)
    keys = []
    for batch in pack_batches(paper.paper_id, routing.chunks, char_budget=budget):
        quote = batch.chunks[0].text
        key = cache_key(settings.model, settings.prompt_version, load_prompt(settings.prompt_version),
                        build_user_prompt(routing.context, batch))
        cache.put(key, json.dumps({
            "materials": [{"mention": "NMCP", "formula": "Na4MnCr(PO4)3", "evidence_quote": quote}],
            "measurements": [{"material_mention": "NMCP", "property": "specific_capacity", "value": 130,
                              "unit": "mAh/g", "evidence_quote": quote, "conditions": {"c_rate": 0.1}}],
        }), {}, model=settings.model, prompt_version=settings.prompt_version)
        keys.append(key)
    return keys


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    monkeypatch.setattr(prepare_lora_data, "PROJECT_ROOT", root)
    monkeypatch.setattr(extract_llm, "PROJECT_ROOT", root)
    cache_path = root / "teacher.sqlite3"
    for key, value in {
        "EXTRACTION_MODEL": "offline-r7-teacher", "EXTRACTION_PROMPT_VERSION": "extract_v2",
        "EXTRACTION_BATCH_CHARS": "6000", "EXTRACTION_CACHE_PATH": str(cache_path),
    }.items():
        monkeypatch.setenv(key, value)
    settings = ExtractionSettings(_env_file=None)
    gold_ids = [f"G{index:02d}" for index in range(30)]
    ids = ["P0543", "P900", *gold_ids, "GOLD_ALIAS"]
    registry = [{"paper_id": pid, "sha256": _sha(f"PDF-{pid}".encode()),
                 "parse_status": "done", "screen_label": "cathode_research"} for pid in ids]
    registry[-1]["sha256"] = registry[2]["sha256"]
    registry_path = root / "data/processed/corpus_registry.jsonl"
    registry_path.parent.mkdir(parents=True)
    registry_path.write_text("".join(json.dumps(row) + "\n" for row in registry))
    gold_path = root / "data/gold/papers.csv"
    gold_path.parent.mkdir(parents=True)
    gold_path.write_text("paper_id,split\n" + "".join(f"{pid},test\n" for pid in gold_ids))
    prompt_hash = _sha(load_prompt(settings.prompt_version).encode())
    rows = []
    cache = ResponseCache(cache_path)
    for pid in ids:
        repeat = 8 if pid == "P0543" else 1
        paragraphs = [
            f"NMCP specimen segment {index} delivers 130 mAh/g at 0.1C after 100 cycles. "
            + "The electrode maintained consistent performance in repeated measurements. " * 7
            for index in range(repeat)
        ]
        markdown = "# Source title\n\n# Results\n\n" + "\n\n".join(paragraphs)
        directory = root / "data/processed/mineru" / f"{pid}_z"
        directory.mkdir(parents=True)
        markdown_path = directory / "full.md"
        markdown_path.write_text(markdown)
        title = f"Frozen title for {pid}"
        paper = PaperInput(pid, markdown, title)
        budget = 2000 if pid == "P0543" else 6000
        keys = _prime(cache, settings, paper, budget)
        manifest = {
            "model": settings.model, "prompt_version": settings.prompt_version,
            "paper_ids": [pid], "failed_papers": [], "modalities": ["caption", "table", "text"],
            "runtime": {"batch_char_budget": budget} if pid == "P0543" else None,
        }
        manifest_path = root / "source_manifests" / f"{pid}.json"
        manifest_path.parent.mkdir(exist_ok=True)
        manifest_path.write_text(json.dumps(manifest))
        rows.append({
            "paper_id": pid, "markdown_path": str(markdown_path), "markdown_sha256": _sha(markdown_path.read_bytes()),
            "title": title, "source_manifest": str(manifest_path),
            "source_manifest_sha256": _sha(manifest_path.read_bytes()), "system_prompt_sha256": prompt_hash,
            "replay_config": {"model": settings.model, "prompt_version": settings.prompt_version,
                              "batch_char_budget": budget, "modalities": ["caption", "table", "text"]},
            "runtime_from_source": pid == "P0543", "cache_keys": keys,
        })
    cache.close()
    # The frozen source must win over both the first-directory heuristic and a changed title table.
    alternate = root / "data/processed/mineru/P900_a"
    alternate.mkdir()
    (alternate / "full.md").write_text("NMCP delivers 117 mAh/g at 0.5C in an alternate document.")
    title_path = root / "outputs/paper/tables/literature_master.csv"
    title_path.parent.mkdir(parents=True)
    title_path.write_text("paper_id,title\nP0543,A changed global title\nP900,Another changed global title\n")
    snapshot = root / "input_snapshot.jsonl"
    snapshot.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return SimpleNamespace(root=root, settings=settings, snapshot=snapshot, rows=rows, registry=registry,
                           registry_path=registry_path, out=root / "export", cache_path=cache_path, gold_ids=gold_ids)


def _run(fixture, *, snapshot=True):
    args = ["--out-dir", str(fixture.out), "--val-fraction", "0.5"]
    if snapshot:
        args += ["--input-snapshot", str(fixture.snapshot)]
    return prepare_lora_data.main(args)


def _rewrite_snapshot(fixture):
    fixture.snapshot.write_text("".join(json.dumps(row) + "\n" for row in fixture.rows))


def test_end_to_end_snapshot_export_binds_every_data_line_and_keeps_all_gates_closed(fixture):
    cache_mtime = fixture.cache_path.stat().st_mtime_ns
    fixture.out.mkdir()  # A preexisting empty destination is allowed.
    assert _run(fixture) == 0
    summary = json.loads((fixture.out / "data_summary.json").read_text())
    split = json.loads((fixture.out / "split_manifest.json").read_text())
    assert summary["gold_paper_count"] == summary["gold_sha256_count"] == 30
    assert summary["excluded_gold_papers"] == 31 and summary["excluded_gold_aliases"] == 1
    assert summary["batches_missing_in_cache"] == 0
    assert set(split["train_paper_ids"] + split["val_paper_ids"]) == {"P0543", "P900"}
    assert not set(split["train_sha256"]) & set(split["val_sha256"])
    exported = []
    for name in ("train", "val"):
        data_lines = (fixture.out / f"{name}.jsonl").read_bytes().splitlines()
        sidecars = [json.loads(line) for line in (fixture.out / f"{name}.provenance.jsonl").read_text().splitlines()]
        assert len(data_lines) == len(sidecars) > 0
        for number, (line, sidecar) in enumerate(zip(data_lines, sidecars, strict=True), start=1):
            assert set(json.loads(line)) == {"messages"}
            assert sidecar["line_number"] == number and sidecar["data_line_sha256"] == _sha(line)
            assert sidecar["data_line_sha256"] != _sha(line + b"\n")
            for field in ("paper_id", "source_sha256", "batch_id"):
                assert sidecar[field] == sidecar["provenance"][field]
            assert sidecar["provenance"]["replay_source"] == "input_snapshot"
            assert sidecar["provenance"]["claim_support"] == "not_assessed"
            assert sidecar["example_id"] == _sha(json.dumps(
                sidecar["provenance"], sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
            ).encode())
            exported.append(sidecar)
    small_batch = [row for row in exported if row["paper_id"] == "P0543"]
    assert len(small_batch) == len(fixture.rows[0]["cache_keys"]) > 1
    assert all(row["provenance"]["replay_config"]["batch_char_budget"] == 2000 for row in small_batch)
    for report in (summary, split):
        assert report["policy_version"] == "r7_source_candidate_v2"
        assert report["artifact_status"] == "candidate_only"
        assert report["quality_certified"] is report["training_authorized"] is False
        assert report["condition_support"] == report["material_claim_support"] == "not_assessed"
    manifest = json.loads((fixture.out / "file_manifest.json").read_text())
    assert manifest["schema_version"] == "r7_candidate_export_v1"
    assert set(manifest["files"]) == {path.name for path in fixture.out.iterdir()} - {"file_manifest.json"}
    for name, record in manifest["files"].items():
        content = (fixture.out / name).read_bytes()
        assert record["sha256"] == _sha(content)
        assert record["row_count"] == (len(content.splitlines()) if name.endswith(".jsonl") else None)
    assert (fixture.out / "input_snapshot.jsonl").read_bytes() == fixture.snapshot.read_bytes()
    assert manifest["source_inputs"]["input_snapshot"]["sha256"] == _sha(fixture.snapshot.read_bytes())
    assert manifest["source_config_sha256"] == summary["source_config_sha256"]
    assert fixture.cache_path.stat().st_mtime_ns == cache_mtime
    info = json.loads((fixture.out / "dataset_info.json").read_text())
    assert info["sib_extract"]["file_name"] == "train.jsonl"
    assert info["sib_extract_val"]["file_name"] == "val.jsonl"


@pytest.mark.parametrize("source", ["markdown", "source_manifest", "system_prompt", "model", "prompt_version"])
def test_snapshot_source_or_configuration_mismatch_leaves_no_export(fixture, source):
    row = fixture.rows[0]
    if source in {"markdown", "source_manifest"}:
        row[f"{source}_sha256"] = "0" * 64
    elif source == "system_prompt":
        row["system_prompt_sha256"] = "0" * 64
    else:
        row["replay_config"][source] = "wrong"
    _rewrite_snapshot(fixture)
    with pytest.raises(SystemExit) as raised:
        _run(fixture)
    assert raised.value.code == 2
    assert not fixture.out.exists() and not list(fixture.out.parent.glob(".export.staging-*"))


@pytest.mark.parametrize("bad_snapshot", ["duplicate", "missing", "cache_order"])
def test_ambiguous_incomplete_or_nonmatching_replay_snapshot_is_rejected(fixture, bad_snapshot):
    if bad_snapshot == "duplicate":
        fixture.rows.append(dict(fixture.rows[0]))
    elif bad_snapshot == "missing":
        fixture.rows.pop(0)
    else:
        fixture.rows[0]["cache_keys"] = list(reversed(fixture.rows[0]["cache_keys"]))
    _rewrite_snapshot(fixture)
    with pytest.raises(SystemExit):
        _run(fixture)
    assert not fixture.out.exists()


def test_missing_any_gold_pdf_hash_blocks_alias_safe_export(fixture):
    fixture.registry[-3]["sha256"] = ""
    fixture.registry_path.write_text("".join(json.dumps(row) + "\n" for row in fixture.registry))
    with pytest.raises(SystemExit):
        _run(fixture)
    assert not fixture.out.exists()


def test_nonempty_destination_and_historical_snapshot_are_preserved(fixture):
    fixture.out.mkdir()
    sentinel = fixture.out / "historical.jsonl"
    sentinel.write_bytes(b"historical evidence\n")
    with pytest.raises(SystemExit):
        _run(fixture)
    assert list(fixture.out.iterdir()) == [sentinel] and sentinel.read_bytes() == b"historical evidence\n"


def test_output_symlink_is_rejected_without_replacing_empty_target(fixture):
    target = fixture.root / "real-empty"
    target.mkdir()
    fixture.out.symlink_to(target, target_is_directory=True)
    with pytest.raises(SystemExit):
        _run(fixture)
    assert fixture.out.is_symlink() and not list(target.iterdir())


def test_staging_io_failure_never_publishes_a_partial_dataset(fixture, monkeypatch):
    original = Path.write_bytes

    def fail(path, content):
        if ".export.staging-" in str(path) and path.name == "val.jsonl":
            raise OSError("synthetic write failure")
        return original(path, content)

    monkeypatch.setattr(Path, "write_bytes", fail)
    with pytest.raises(SystemExit):
        _run(fixture)
    assert not fixture.out.exists() and not list(fixture.out.parent.glob(".export.staging-*"))


def test_legacy_selection_remains_explicit_global_settings_candidate(fixture):
    papers = extract_llm.resolve_papers(argparse.Namespace(
        paper=["P0543", "P900"], gold_split=None, all_mineru=False, limit=0,
    ))
    cache = ResponseCache(fixture.cache_path)
    for paper in papers:
        _prime(cache, fixture.settings, paper, 6000)
    cache.close()
    assert _run(fixture, snapshot=False) == 0
    summary = json.loads((fixture.out / "data_summary.json").read_text())
    assert summary["replay_source"] == "global_settings" and summary["artifact_status"] == "candidate_only"
    manifest = json.loads((fixture.out / "file_manifest.json").read_text())
    assert "input_snapshot" not in manifest["source_inputs"]
    assert not (fixture.out / "input_snapshot.jsonl").exists()
