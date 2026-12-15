"""Attack tests for the independent R7 source audit. All source/cache files are synthetic."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from backend.infrastructure.ingestion.llm_extraction.cache import cache_key
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches, route_paper
from backend.infrastructure.ingestion.llm_extraction.runner import build_user_prompt, load_prompt
from backend.infrastructure.ingestion.llm_extraction.schemas import ChunkExtraction
from scripts.audit_lora_data import POLICY, audit_sft, canonical, sha


def _write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False) + "\n")


def _bind_files(directory):
    manifest_path = directory / "file_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"] = {p.name: {"sha256": sha(p.read_bytes()),
                                  "row_count": len(p.read_text().splitlines()) if p.suffix == ".jsonl" else None}
                         for p in directory.iterdir() if p.is_file() and p.name != "file_manifest.json"}
    _write_json(manifest_path, manifest)


@pytest.fixture
def exported(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    cache = tmp_path / "cache.sqlite3"
    connection = sqlite3.connect(cache)
    connection.execute("CREATE TABLE responses (key TEXT PRIMARY KEY, content TEXT, usage TEXT DEFAULT '{}')")
    system = load_prompt("extract_v2")
    registry, snapshots, ids, pdfs = [], [], {}, {}
    for split, value in (("train", 130), ("val", 140), ("gold", 110)):
        pid = f"paper-{split}"
        pdf_hash = sha(f"pdf-{split}")
        source = tmp_path / f"{split}.md"
        quote = f"Sample-A delivers a specific capacity of {value} mAh/g at 1C."
        source.write_text(quote)
        source_manifest = tmp_path / f"{split}-manifest.json"
        _write_json(source_manifest, {"paper_ids": [pid], "model": "teacher", "prompt_version": "extract_v2",
                                      "runtime": {"batch_char_budget": 6000}, "modalities": ["text", "table", "caption"]})
        registry.append({"paper_id": pid, "sha256": pdf_hash, "parse_status": "done", "screen_label": "cathode_research"})
        routing = route_paper(pid, quote, title=f"Title {split}")
        [batch] = pack_batches(pid, routing.chunks, char_budget=6000)
        user = build_user_prompt(routing.context, batch)
        key = cache_key("teacher", "extract_v2", system, user)
        snapshots.append({"paper_id": pid, "markdown_path": str(source), "markdown_sha256": sha(source.read_bytes()),
                          "title": f"Title {split}", "source_manifest": str(source_manifest),
                          "source_manifest_sha256": sha(source_manifest.read_bytes()), "system_prompt_sha256": sha(system),
                          "replay_config": {"model": "teacher", "prompt_version": "extract_v2", "batch_char_budget": 6000,
                                            "modalities": ["text", "table", "caption"]}, "cache_keys": [key]})
        if split == "gold":
            continue
        target = ChunkExtraction.model_validate({"materials": [{"mention": "Sample-A", "evidence_quote": quote}],
                                                 "measurements": [{"material_mention": "Sample-A", "property": "specific_capacity",
                                                                   "value": value, "unit": "mAh/g", "evidence_quote": quote,
                                                                   "conditions": {"c_rate": 1}}]})
        text = json.dumps(target.model_dump(mode="json"), ensure_ascii=False)
        connection.execute("INSERT INTO responses(key,content) VALUES (?,?)", (key, text))
        provenance = {"paper_id": pid, "source_sha256": pdf_hash, "batch_id": batch.batch_id,
                      "input_chunk_ids": [c.chunk_id for c in batch.chunks],
                      "chunks": [{"index": c.index, "modality": c.modality, "text_sha256": sha(c.text)} for c in batch.chunks],
                      "source_markdown_text_sha256": sha(quote), "cache_key": key, "cache_response_sha256": sha(text),
                      "system_prompt_sha256": sha(system), "user_prompt_sha256": sha(user), "target_sha256": sha(text),
                      "policy_version": POLICY, "claim_support": "not_assessed", "artifact_status": "candidate_only",
                      "replay_source": "input_snapshot",
                      "replay_config": {"model": "teacher", "prompt_version": "extract_v2",
                                        "batch_char_budget": 6000, "modalities": ["text", "table", "caption"]}}
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user},
                    {"role": "assistant", "content": text}]
        line = canonical({"messages": messages})
        (data / f"{split}.jsonl").write_text(line + "\n")
        sidecar = {"line_number": 1, "data_line_sha256": sha(line), "example_id": sha(canonical(provenance)),
                   "paper_id": pid, "source_sha256": pdf_hash, "batch_id": batch.batch_id, "provenance": provenance}
        (data / f"{split}.provenance.jsonl").write_text(canonical(sidecar) + "\n")
        ids[split], pdfs[split] = [pid], [pdf_hash]
    connection.commit()
    connection.close()
    registry_path, gold = tmp_path / "registry.jsonl", tmp_path / "gold.csv"
    registry_path.write_text("".join(canonical(row) + "\n" for row in registry))
    gold.write_text("paper_id\npaper-gold\n")
    (data / "input_snapshot.jsonl").write_text("".join(canonical(row) + "\n" for row in snapshots))
    original_snapshot = tmp_path / "original_snapshot.jsonl"
    original_snapshot.write_bytes((data / "input_snapshot.jsonl").read_bytes())
    system_path = Path(__file__).resolve().parents[2] / "backend/infrastructure/ingestion/llm_extraction/prompts/extract_v2.md"
    config = {"model": "teacher", "prompt_version": "extract_v2", "cache_path": str(cache),
              "system_prompt_sha256": sha(system), "val_fraction": 0.5, "policy_version": POLICY,
              "replay_source": "input_snapshot", "input_snapshot_sha256": sha(original_snapshot.read_bytes())}
    common = {"policy_version": POLICY, "artifact_status": "candidate_only", "quality_certified": False,
              "training_authorized": False, "claim_support": "not_assessed", "condition_support": "not_assessed",
              "material_claim_support": "not_assessed", "source_config_sha256": sha(canonical(config)),
              "replay_source": "input_snapshot", "input_snapshot_sha256": config["input_snapshot_sha256"]}
    _write_json(data / "data_summary.json", {**common,
                                            "prompt_version": "extract_v2", "teacher": "teacher",
                                            "train": 1, "val": 1, "batches_seen": 2, "items_kept": 2})
    _write_json(data / "split_manifest.json", {**common, "train_paper_ids": ids["train"], "val_paper_ids": ids["val"],
                                              "train_sha256": pdfs["train"], "val_sha256": pdfs["val"]})
    registration = {"formatting": "sharegpt", "columns": {"messages": "messages"},
                    "tags": {"role_tag": "role", "content_tag": "content", "user_tag": "user",
                             "assistant_tag": "assistant", "system_tag": "system"}}
    _write_json(data / "dataset_info.json", {"sib_extract": {**registration, "file_name": "train.jsonl"},
                                           "sib_extract_val": {**registration, "file_name": "val.jsonl"}})
    _write_json(data / "file_manifest.json", {"schema_version": "r7_candidate_export_v1", "files": {},
                                            "source_config": config, "source_config_sha256": sha(canonical(config)),
                                            "source_inputs": {"registry": {"path": str(registry_path), "sha256": sha(registry_path.read_bytes())},
                                                              "input_snapshot": {"path": str(original_snapshot), "sha256": sha(original_snapshot.read_bytes())},
                                                              "system_prompt": {"path": str(system_path), "sha256": sha(system_path.read_bytes())},
                                                              "gold_papers": {"path": str(gold), "sha256": sha(gold.read_bytes())}}})
    _bind_files(data)
    return data, cache, registry_path, gold


def test_audit_proves_file_source_cache_and_split_chain_without_quality_approval(exported):
    report = audit_sft(*exported)
    assert report["technical_pass"] is True, report
    assert report["errors_n"] == 0 and report["counts"]["source_batches"] == 2
    assert report["counts"]["measurement_targets_value_grounded_semantics_unassessed"] == 2
    assert report["training_authorized"] is report["quality_certified"] is False


def _tamper_target(exported, change):
    data, *_ = exported
    example = json.loads((data / "train.jsonl").read_text())
    target = json.loads(example["messages"][2]["content"])
    change(target)
    example["messages"][2]["content"] = canonical(target)
    line = canonical(example)
    (data / "train.jsonl").write_text(line + "\n")
    sidecar = json.loads((data / "train.provenance.jsonl").read_text())
    sidecar["data_line_sha256"] = sha(line)
    sidecar["provenance"]["target_sha256"] = sha(example["messages"][2]["content"])
    sidecar["example_id"] = sha(canonical(sidecar["provenance"]))
    (data / "train.provenance.jsonl").write_text(canonical(sidecar) + "\n")
    _bind_files(data)


def test_rehashing_an_altered_condition_does_not_make_it_the_teacher_target(exported):
    _tamper_target(exported, lambda target: target["measurements"][0]["conditions"].update({"c_rate": 999}))
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "target_not_filtered_teacher" for row in report["issues"])


def test_rehashing_empty_target_is_not_a_true_empty_teacher_output(exported):
    _tamper_target(exported, lambda target: target.update({"materials": [], "measurements": []}))
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "filtered_failure_as_empty" for row in report["issues"])


def test_source_markdown_change_is_detected_without_relying_on_export_hashes(exported):
    data, *_ = exported
    snapshot = json.loads((data / "input_snapshot.jsonl").read_text().splitlines()[0])
    Path(snapshot["markdown_path"]).write_text("A changed source without a measurement.")
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "markdown_sha_mismatch" for row in report["issues"])


def test_missing_cache_is_detected_even_when_export_and_sidecar_are_untouched(exported):
    _, cache, *_ = exported
    with sqlite3.connect(cache) as connection:
        connection.execute("DELETE FROM responses")
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "missing_source_cache" for row in report["issues"])


def test_false_saved_split_manifest_is_not_accepted_after_rehash(exported):
    data, *_ = exported
    split = json.loads((data / "split_manifest.json").read_text())
    split["train_paper_ids"] = ["another-paper"]
    _write_json(data / "split_manifest.json", split)
    _bind_files(data)
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "split_manifest_papers" for row in report["issues"])


def test_duplicate_raw_teacher_keys_are_rejected_even_after_response_rebinding(exported):
    data, cache, *_ = exported
    sidecar = json.loads((data / "train.provenance.jsonl").read_text())
    with sqlite3.connect(cache) as connection:
        key = sidecar["provenance"]["cache_key"]
        original = connection.execute("SELECT content FROM responses WHERE key=?", (key,)).fetchone()[0]
        duplicate = '{"materials": [],' + original[1:]
        connection.execute("UPDATE responses SET content=? WHERE key=?", (duplicate, key))
    sidecar["provenance"]["cache_response_sha256"] = sha(duplicate)
    sidecar["example_id"] = sha(canonical(sidecar["provenance"]))
    (data / "train.provenance.jsonl").write_text(canonical(sidecar) + "\n")
    _bind_files(data)
    assert audit_sft(*exported)["technical_pass"] is False


def test_truncated_cache_metadata_cannot_pass_audit(exported):
    _, cache, *_ = exported
    with sqlite3.connect(cache) as connection:
        connection.execute('UPDATE responses SET usage=?', (json.dumps({"finish_reason": "length"}),))
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "truncated_teacher_cache" for row in report["issues"])


def test_exported_runtime_must_match_the_bound_original_snapshot(exported):
    data, *_ = exported
    rows = [json.loads(line) for line in (data / "input_snapshot.jsonl").read_text().splitlines()]
    rows[0]["replay_config"]["batch_char_budget"] = 123
    (data / "input_snapshot.jsonl").write_text("".join(canonical(row) + "\n" for row in rows))
    _bind_files(data)
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "exported_snapshot_differs_from_bound_input" for row in report["issues"])


@pytest.mark.parametrize(("name", "field", "value"), [
    ("data_summary.json", "claim_support", "certified"),
    ("data_summary.json", "condition_support", "certified"),
    ("split_manifest.json", "material_claim_support", "certified"),
    ("split_manifest.json", "training_authorized", True),
    ("split_manifest.json", "quality_certified", True),
])
def test_candidate_gates_cannot_be_upgraded_by_rehashing_files(exported, name, field, value):
    data, *_ = exported
    metadata = json.loads((data / name).read_text())
    metadata[field] = value
    _write_json(data / name, metadata)
    _bind_files(data)
    assert audit_sft(*exported)["technical_pass"] is False


def test_dataset_registration_must_point_at_the_audited_training_file(exported):
    data, *_ = exported
    info = json.loads((data / "dataset_info.json").read_text())
    info["sib_extract"]["file_name"] = "some-other-data.jsonl"
    _write_json(data / "dataset_info.json", info)
    _bind_files(data)
    assert audit_sft(*exported)["technical_pass"] is False


def test_source_config_hash_is_independently_recomputed(exported):
    data, *_ = exported
    manifest = json.loads((data / "file_manifest.json").read_text())
    manifest["source_config"]["model"] = "another teacher"
    _write_json(data / "file_manifest.json", manifest)
    assert audit_sft(*exported)["technical_pass"] is False


def _rewrite_sidecar(data, change):
    path = data / "train.provenance.jsonl"
    sidecar = json.loads(path.read_text())
    change(sidecar)
    sidecar["example_id"] = sha(canonical(sidecar["provenance"]))
    path.write_text(canonical(sidecar) + "\n")
    _bind_files(data)


@pytest.mark.parametrize("field", ["model", "prompt_version"])
def test_rehashed_per_example_teacher_config_must_match_source(exported, field):
    data, *_ = exported
    _rewrite_sidecar(data, lambda row: row["provenance"]["replay_config"].update({field: "wrong"}))
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "example_replay_config_mismatch" for row in report["issues"])


@pytest.mark.parametrize(("field", "value"), [
    ("training_authorized", True), ("quality_certified", True),
    ("condition_support", "certified"), ("material_claim_support", "certified"), ("nonce", "another-id"),
])
def test_rehashed_provenance_cannot_add_undeclared_or_approval_fields(exported, field, value):
    data, *_ = exported
    _rewrite_sidecar(data, lambda row: row["provenance"].update({field: value}))
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "provenance_fields" for row in report["issues"])


@pytest.mark.parametrize("nonce", [False, True])
def test_rehashed_duplicate_source_batch_is_not_another_training_example(exported, nonce):
    data, *_ = exported
    line = (data / "train.jsonl").read_text()
    (data / "train.jsonl").write_text(line * 2)
    sidecar_path = data / "train.provenance.jsonl"
    original = sidecar_path.read_text()
    duplicate = json.loads(original)
    duplicate["line_number"] = 2
    if nonce:
        duplicate["provenance"]["nonce"] = "another-id"
    duplicate["example_id"] = sha(canonical(duplicate["provenance"]))
    sidecar_path.write_text(original + canonical(duplicate) + "\n")
    summary = json.loads((data / "data_summary.json").read_text())
    summary.update({"train": 2, "items_kept": 3})
    _write_json(data / "data_summary.json", summary)
    _bind_files(data)
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "duplicate_source_batch" for row in report["issues"])


def test_rebound_snapshots_cannot_erase_original_teacher_manifest(exported):
    data, *_ = exported
    manifest_path = data / "file_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    original = Path(manifest["source_inputs"]["input_snapshot"]["path"])
    rows = [json.loads(line) for line in original.read_text().splitlines()]
    for row in rows:
        row.pop("source_manifest")
        row.pop("source_manifest_sha256")
    content = "".join(canonical(row) + "\n" for row in rows)
    original.write_text(content)
    (data / "input_snapshot.jsonl").write_text(content)
    manifest["source_inputs"]["input_snapshot"]["sha256"] = sha(content)
    manifest["source_config"]["input_snapshot_sha256"] = sha(content)
    manifest["source_config_sha256"] = sha(canonical(manifest["source_config"]))
    _write_json(manifest_path, manifest)
    for name in ("data_summary.json", "split_manifest.json"):
        metadata = json.loads((data / name).read_text())
        metadata["input_snapshot_sha256"] = sha(content)
        metadata["source_config_sha256"] = manifest["source_config_sha256"]
        _write_json(data / name, metadata)
    _bind_files(data)
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "missing_teacher_manifest_binding" for row in report["issues"])


@pytest.mark.parametrize("same_content", [False, True])
def test_source_prompt_binding_must_be_the_actually_loaded_frozen_file(exported, same_content):
    data, *_ = exported
    manifest_path = data / "file_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    unrelated = data.parent / "another-prompt.md"
    unrelated.write_text(load_prompt("extract_v2") if same_content else "Unrelated prompt.")
    manifest["source_inputs"]["system_prompt"] = {"path": str(unrelated), "sha256": sha(unrelated.read_bytes())}
    _write_json(manifest_path, manifest)
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "loaded_system_prompt_binding_mismatch" for row in report["issues"])


@pytest.mark.parametrize("attack", ["value_string", "value_bool", "condition_string", "duplicate_materials"])
def test_raw_target_cannot_be_silently_repaired_by_pydantic(exported, attack):
    data, *_ = exported
    path = data / "train.jsonl"
    example = json.loads(path.read_text())
    target = json.loads(example["messages"][2]["content"])
    if attack == "value_string":
        target["measurements"][0]["value"] = "130"
    elif attack == "value_bool":
        target["measurements"][0]["value"] = True
    elif attack == "condition_string":
        target["measurements"][0]["conditions"]["c_rate"] = "1"
    text = canonical(target)
    if attack == "duplicate_materials":
        text = '{"materials":[],' + text[1:]
    example["messages"][2]["content"] = text
    line = canonical(example)
    path.write_text(line + "\n")
    _rewrite_sidecar(data, lambda row: (row.update({"data_line_sha256": sha(line)}),
                                     row["provenance"].update({"target_sha256": sha(text)})))
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "invalid_raw_target_payload" for row in report["issues"])


@pytest.mark.parametrize("field", ["materials", "measurements"])
def test_explicit_empty_target_array_cannot_be_omitted_and_restored_by_defaults(exported, field):
    data, cache, *_ = exported
    # First establish a valid teacher/target pair with one explicitly empty array.
    _tamper_target(exported, lambda target: target.update({field: []}))
    target_text = json.loads((data / "train.jsonl").read_text())["messages"][2]["content"]
    sidecar = json.loads((data / "train.provenance.jsonl").read_text())
    with sqlite3.connect(cache) as connection:
        connection.execute("UPDATE responses SET content=? WHERE key=?", (target_text, sidecar["provenance"]["cache_key"]))
    _rewrite_sidecar(data, lambda row: row["provenance"].update({"cache_response_sha256": sha(target_text)}))
    if field == "measurements":
        summary = json.loads((data / "data_summary.json").read_text())
        summary["items_kept"] = 1
        _write_json(data / "data_summary.json", summary)
        _bind_files(data)
    assert audit_sft(*exported)["technical_pass"] is True
    # Deleting it changes the raw parser contract even though Pydantic fills [].
    _tamper_target(exported, lambda target: target.pop(field))
    report = audit_sft(*exported)
    assert report["technical_pass"] is False
    assert any(row["reason"] == "invalid_raw_target_payload" for row in report["issues"])
