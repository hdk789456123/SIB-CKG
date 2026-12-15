"""Read-only source-chain audit of R7 candidate SFT exports; never trains a model.

A passing audit proves the declared deterministic source policy and split/file integrity.
It does not certify material/condition claims, authorize GPU use, or approve weak labels.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.llm_extraction.cache import cache_key
from backend.infrastructure.ingestion.llm_extraction.client import parse_extraction
from backend.infrastructure.ingestion.llm_extraction.grounding import (
    exact_quote_chunk_ids,
    ground_value,
)
from backend.infrastructure.ingestion.llm_extraction.normalize import normalize_value
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches, route_paper
from backend.infrastructure.ingestion.llm_extraction.runner import (
    PROMPT_DIR,
    build_user_prompt,
    load_prompt,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CANONICAL_UNITS,
    CONDITION_FIELDS,
    ChunkExtraction,
    Conditions,
    ControlObservationItem,
    MaterialItem,
    MeasurementItem,
)
from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

POLICY = "r7_source_candidate_v2"
PROVENANCE_FIELDS = {
    "artifact_status", "batch_id", "cache_key", "cache_response_sha256", "chunks", "claim_support",
    "input_chunk_ids", "paper_id", "policy_version", "replay_config", "replay_source",
    "source_markdown_text_sha256", "source_sha256", "system_prompt_sha256", "target_sha256", "user_prompt_sha256",
}
REPLAY_FIELDS = {"batch_char_budget", "modalities", "model", "prompt_version"}
SIDECAR_FIELDS = {"line_number", "data_line_sha256", "example_id", "paper_id", "source_sha256", "batch_id", "provenance"}


def sha(data: str | bytes) -> str:
    return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def strict_object(text: str) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def finite(text):
        value = float(text)
        if not math.isfinite(value):
            raise ValueError("nonfinite JSON number")
        return value

    def reject(text):
        raise ValueError(f"nonfinite JSON constant: {text}")

    value = json.loads(text, object_pairs_hook=unique, parse_float=finite, parse_constant=reject)
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def valid_teacher(content: str, *, allow_fence: bool = True) -> bool:
    try:
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.IGNORECASE) if allow_fence else content
        raw = strict_object(text)
    except (ValueError, TypeError, OverflowError, RecursionError):
        return False
    if not {"materials", "measurements"} <= set(raw) or set(raw) - set(ChunkExtraction.model_fields):
        return False
    for key, model in (("materials", MaterialItem), ("measurements", MeasurementItem), ("controls", ControlObservationItem)):
        values = raw.get(key, [])
        if not isinstance(values, list) or any(not isinstance(item, dict) or set(item) - set(model.model_fields) for item in values):
            return False
    for item in raw.get("measurements", []):
        value = item.get("value")
        if type(value) not in (int, float) or not math.isfinite(value):
            return False
        conditions = item.get("conditions", {})
        if not isinstance(conditions, dict) or set(conditions) - set(Conditions.model_fields):
            return False
        for name in CONDITION_FIELDS:
            number = conditions.get(name)
            if number is None:
                continue
            if type(number) not in (int, float) or not math.isfinite(number):
                return False
            if name == "cycle_number" and (number < 0 or int(number) != number):
                return False
    return True


def read_objects(path: Path) -> list[dict]:
    return [strict_object(line) for line in path.read_text().splitlines() if line.strip()]


def audit_sft(data_dir: Path, cache_path: Path, registry_path: Path, gold_path: Path) -> dict[str, Any]:
    report: dict[str, Any] = {
        "policy_version": POLICY, "artifact_status": "candidate_only", "training_authorized": False,
        "quality_certified": False, "material_condition_claim_support": "not_assessed",
        "api_calls": 0, "gpu_training": False, "checks": 0, "errors_n": 0, "issues": [],
        "data_dir": str(data_dir.resolve()),
    }

    def check(condition: bool, reason: str, location: str = "") -> bool:
        report["checks"] += 1
        if not condition:
            report["errors_n"] += 1
            if len(report["issues"]) < 100:
                report["issues"].append({"reason": reason, "location": location})
        return condition

    def candidate_status(value: dict, location: str) -> None:
        check(value.get("policy_version") == POLICY and value.get("artifact_status") == "candidate_only",
              "candidate_policy_status", location)
        check(value.get("quality_certified") is False and value.get("training_authorized") is False,
              "authorization_or_quality_overstated", location)
        for name in ("claim_support", "condition_support", "material_claim_support"):
            check(value.get(name) == "not_assessed", "semantic_support_overstated", f"{location}:{name}")

    counts = Counter()
    try:
        manifest = strict_object((data_dir / "file_manifest.json").read_text())
        check(set(manifest) == {"schema_version", "files", "source_inputs", "source_config", "source_config_sha256"},
              "unknown_file_manifest_fields")
        check(manifest.get("schema_version") == "r7_candidate_export_v1", "manifest_schema")
        files = manifest["files"]
        required = {"train.jsonl", "val.jsonl", "train.provenance.jsonl", "val.provenance.jsonl",
                    "data_summary.json", "split_manifest.json", "dataset_info.json", "input_snapshot.jsonl"}
        check(required <= set(files), "missing_required_candidate_files")
        check({"registry", "gold_papers", "system_prompt", "input_snapshot"} <= set(manifest["source_inputs"]),
              "missing_required_source_bindings")
        actual_names = {p.name for p in data_dir.iterdir() if p.is_file()}
        check(actual_names == set(files) | {"file_manifest.json"}, "undeclared_or_missing_output_files")
        for name, binding in files.items():
            if not check(Path(name).name == name and name != "file_manifest.json", "unsafe_manifest_filename", name):
                continue
            path = data_dir / name
            if not check(path.is_file(), "missing_manifest_file", name):
                continue
            check(sha(path.read_bytes()) == binding["sha256"], "output_sha_mismatch", name)
            if binding.get("row_count") is not None:
                check(sum(bool(line.strip()) for line in path.read_text().splitlines()) == binding["row_count"],
                      "output_row_count_mismatch", name)
        for name, binding in manifest.get("source_inputs", {}).items():
            if binding:
                path = Path(binding["path"])
                check(path.is_file() and sha(path.read_bytes()) == binding["sha256"], "source_input_sha_mismatch", name)
        for name, path in (("registry", registry_path), ("gold_papers", gold_path)):
            check(manifest["source_inputs"][name]["sha256"] == sha(path.read_bytes()), "auditor_input_binding_mismatch", name)

        summary = strict_object((data_dir / "data_summary.json").read_text())
        split_manifest = strict_object((data_dir / "split_manifest.json").read_text())
        candidate_status(summary, "summary")
        candidate_status(split_manifest, "split_manifest")
        config = manifest["source_config"]
        config_sha = sha(canonical(config))
        check(config_sha == manifest["source_config_sha256"] == summary["source_config_sha256"]
              == split_manifest["source_config_sha256"], "source_config_sha_mismatch")
        snapshot_sha = sha((data_dir / "input_snapshot.jsonl").read_bytes())
        check(snapshot_sha == manifest["source_inputs"]["input_snapshot"]["sha256"]
              == config["input_snapshot_sha256"] == summary["input_snapshot_sha256"]
              == split_manifest["input_snapshot_sha256"], "exported_snapshot_differs_from_bound_input")
        check(config["replay_source"] == summary["replay_source"] == split_manifest["replay_source"] == "input_snapshot"
              and config["policy_version"] == POLICY, "source_config_replay_policy")
        check(config["model"] == summary["teacher"] and config["prompt_version"] == summary["prompt_version"],
              "source_config_teacher_mismatch")
        configured_cache = Path(config["cache_path"])
        if not configured_cache.is_absolute():
            configured_cache = PROJECT_ROOT / configured_cache
        check(configured_cache.resolve() == cache_path.resolve(), "source_config_cache_path")
        info = strict_object((data_dir / "dataset_info.json").read_text())
        check(set(info) == {"sib_extract", "sib_extract_val"}, "dataset_info_keys")
        for dataset, split in (("sib_extract", "train"), ("sib_extract_val", "val")):
            registration = info[dataset]
            check(registration.get("file_name") == f"{split}.jsonl" and registration.get("formatting") == "sharegpt"
                  and registration.get("columns") == {"messages": "messages"}
                  and registration.get("tags") == {"role_tag": "role", "content_tag": "content", "user_tag": "user",
                                                    "assistant_tag": "assistant", "system_tag": "system"},
                  "dataset_info_does_not_bind_audited_messages", dataset)
        check(summary.get("policy_version") == POLICY, "summary_policy")
        check(summary.get("artifact_status") == "candidate_only", "summary_candidate_status")
        check(summary.get("training_authorized") is False and summary.get("quality_certified") is False,
              "summary_overstates_authorization_or_quality")
        registry_rows = read_objects(registry_path)
        registry = {row["paper_id"]: row for row in registry_rows}
        check(len(registry) == len(registry_rows), "duplicate_registry_paper_id")
        with gold_path.open(encoding="utf-8-sig", newline="") as handle:
            gold_ids = {row["paper_id"] for row in csv.DictReader(handle)}
        hashes = {pid: str(row.get("sha256") or "").strip().lower() for pid, row in registry.items()}
        check(all(hashes.get(pid) for pid in gold_ids), "incomplete_gold_pdf_hashes")
        gold_hashes = {hashes[pid] for pid in gold_ids if hashes.get(pid)}
        snapshots_list = read_objects(data_dir / "input_snapshot.jsonl")
        snapshots = {row["paper_id"]: row for row in snapshots_list}
        check(len(snapshots) == len(snapshots_list), "duplicate_snapshot_paper")
        selected_ids = {row["paper_id"] for row in registry_rows if not row.get("duplicate_of")
                        and row.get("parse_status") == "done" and row.get("screen_label") == "cathode_research"}
        check(set(snapshots) == selected_ids, "snapshot_registry_selection_mismatch")
        check(gold_ids <= set(snapshots), "gold_source_chunks_not_available_for_exclusion")
        system = load_prompt(summary["prompt_version"])
        check(config["system_prompt_sha256"] == sha(system), "source_config_prompt_sha")
        prompt_path = (PROMPT_DIR / f"{summary['prompt_version']}.md").resolve()
        prompt_binding = manifest["source_inputs"]["system_prompt"]
        check(Path(prompt_binding["path"]).resolve() == prompt_path
              and prompt_binding["sha256"] == sha(prompt_path.read_bytes()), "loaded_system_prompt_binding_mismatch")
        all_keys: set[str] = set()
        gold_chunks: set[str] = set()
        # Reconstruct actual prompts from local source files, not from exported metadata.
        batches: dict[tuple[str, str], tuple[Any, Any]] = {}
        for pid, snapshot in snapshots.items():
            source = Path(snapshot["markdown_path"])
            check(source.is_file() and sha(source.read_bytes()) == snapshot["markdown_sha256"], "markdown_sha_mismatch", pid)
            if check(bool(snapshot.get("source_manifest")) and bool(snapshot.get("source_manifest_sha256")),
                     "missing_teacher_manifest_binding", pid):
                source_manifest = Path(snapshot["source_manifest"])
                check(source_manifest.is_file() and sha(source_manifest.read_bytes()) == snapshot["source_manifest_sha256"],
                      "teacher_manifest_sha_mismatch", pid)
                origin = strict_object(source_manifest.read_text())
                check(pid in origin.get("paper_ids", []), "paper_absent_from_teacher_manifest", pid)
                check(origin.get("model") == summary["teacher"] and origin.get("prompt_version") == summary["prompt_version"],
                      "teacher_manifest_model_prompt_mismatch", pid)
                failed = {value.get("paper_id") if isinstance(value, dict) else value for value in origin.get("failed_papers", [])}
                check(pid not in failed, "teacher_manifest_paper_failed", pid)
                runtime = origin.get("runtime") or {}
                if runtime.get("batch_char_budget") is not None:
                    check(runtime["batch_char_budget"] == snapshot["replay_config"]["batch_char_budget"],
                          "teacher_manifest_budget_mismatch", pid)
                if snapshot.get("runtime_from_source"):
                    check("batch_char_budget" in runtime, "runtime_from_source_without_runtime", pid)
                if "modalities" in origin:
                    check(sorted(origin["modalities"]) == sorted(snapshot["replay_config"]["modalities"]),
                          "teacher_manifest_modalities_mismatch", pid)
            check(snapshot["system_prompt_sha256"] == sha(system), "snapshot_prompt_sha_mismatch", pid)
            config = snapshot["replay_config"]
            check(set(config) == REPLAY_FIELDS, "snapshot_replay_fields", pid)
            check(config["model"] == summary["teacher"] and config["prompt_version"] == summary["prompt_version"],
                  "snapshot_teacher_mismatch", pid)
            routing = route_paper(pid, source.read_text(encoding="utf-8", errors="replace"), title=snapshot["title"])
            chunks = [chunk for chunk in routing.chunks if chunk.modality in config["modalities"]]
            if pid in gold_ids or hashes.get(pid) in gold_hashes:
                gold_chunks.update(chunk.chunk_id for chunk in routing.chunks)
                continue
            paper_keys = []
            for batch in pack_batches(pid, chunks, char_budget=config["batch_char_budget"]):
                key = cache_key(config["model"], config["prompt_version"], system, build_user_prompt(routing.context, batch))
                paper_keys.append(key)
                batches[(pid, batch.batch_id)] = (routing.context, batch)
                all_keys.add(key)
            check(paper_keys == snapshot["cache_keys"], "snapshot_cache_keys_mismatch", pid)
        counts["source_batches"] = len(batches)
        connection = sqlite3.connect(cache_path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            for key in all_keys:
                check(connection.execute("SELECT 1 FROM responses WHERE key=?", (key,)).fetchone() is not None,
                      "missing_source_cache", key)
            seen: set[str] = set()
            seen_batches: set[tuple[str, str, str]] = set()
            split_ids: dict[str, set[str]] = {}
            split_hashes: dict[str, set[str]] = {}
            split_users: dict[str, set[str]] = {}
            for split in ("train", "val"):
                raw_lines = [line for line in (data_dir / f"{split}.jsonl").read_text().splitlines() if line.strip()]
                examples = read_objects(data_dir / f"{split}.jsonl")
                sidecars = read_objects(data_dir / f"{split}.provenance.jsonl")
                check(len(examples) == len(sidecars), "data_sidecar_cardinality", split)
                split_ids[split], split_hashes[split], split_users[split] = set(), set(), set()
                for number, (line, example, sidecar) in enumerate(zip(raw_lines, examples, sidecars, strict=True), start=1):
                    location = f"{split}:{number}"
                    try:
                        provenance = sidecar["provenance"]
                        check(set(sidecar) == SIDECAR_FIELDS, "sidecar_fields", location)
                        check(set(provenance) == PROVENANCE_FIELDS, "provenance_fields", location)
                        pid, pdf_hash = sidecar["paper_id"], sidecar["source_sha256"]
                        counts[f"{split}_examples"] += 1
                        split_ids[split].add(pid)
                        split_hashes[split].add(pdf_hash)
                        check(sidecar["line_number"] == number and sidecar["data_line_sha256"] == sha(line),
                              "sidecar_line_binding", location)
                        check(sidecar["example_id"] == sha(canonical(provenance)), "example_id_binding", location)
                        check(sidecar["example_id"] not in seen, "duplicate_example", location)
                        seen.add(sidecar["example_id"])
                        check(pid not in gold_ids and pdf_hash not in gold_hashes, "gold_leak", location)
                        check(bool(pdf_hash) and pdf_hash == hashes.get(pid), "registry_pdf_sha_mismatch", location)
                        check(all(provenance.get(key) == sidecar[key] for key in ("paper_id", "source_sha256", "batch_id")),
                              "provenance_identity_mismatch", location)
                        check(provenance["policy_version"] == POLICY and provenance["claim_support"] == "not_assessed"
                              and provenance["artifact_status"] == "candidate_only", "claim_status_overstated", location)
                        messages = example["messages"]
                        check(set(example) == {"messages"} and [m["role"] for m in messages] == ["system", "user", "assistant"],
                              "message_schema", location)
                        context, batch = batches[(pid, sidecar["batch_id"])]
                        check(not any(chunk.chunk_id in gold_chunks for chunk in batch.chunks), "gold_chunk_content_overlap", location)
                        user = build_user_prompt(context, batch)
                        check(messages[0]["content"] == system and messages[1]["content"] == user, "source_prompt_mismatch", location)
                        split_users[split].add(sha(user))
                        target_text = messages[2]["content"]
                        check(provenance["system_prompt_sha256"] == sha(system)
                              and provenance["user_prompt_sha256"] == sha(user)
                              and provenance["target_sha256"] == sha(target_text), "message_hash_mismatch", location)
                        source = Path(snapshots[pid]["markdown_path"])
                        check(provenance["source_markdown_text_sha256"] == sha(source.read_text(encoding="utf-8", errors="replace")),
                              "source_markdown_text_sha_mismatch", location)
                        replay = provenance["replay_config"]
                        check(set(replay) == REPLAY_FIELDS
                              and replay["model"] == snapshots[pid]["replay_config"]["model"]
                              and replay["prompt_version"] == snapshots[pid]["replay_config"]["prompt_version"]
                              and replay["batch_char_budget"] == snapshots[pid]["replay_config"]["batch_char_budget"]
                              and sorted(replay["modalities"]) == sorted(snapshots[pid]["replay_config"]["modalities"])
                              and provenance["replay_source"] == "input_snapshot", "example_replay_config_mismatch", location)
                        check(provenance["input_chunk_ids"] == [chunk.chunk_id for chunk in batch.chunks]
                              and provenance["chunks"] == [{"index": c.index, "modality": c.modality, "text_sha256": sha(c.text)}
                                                           for c in batch.chunks], "source_chunk_binding", location)
                        key = cache_key(summary["teacher"], summary["prompt_version"], system, user)
                        check(provenance["cache_key"] == key, "cache_key_mismatch", location)
                        source_batch = (pid, batch.batch_id, key)
                        check(source_batch not in seen_batches, "duplicate_source_batch", location)
                        seen_batches.add(source_batch)
                        cached = connection.execute("SELECT content,usage FROM responses WHERE key=?", (key,)).fetchone()
                        check(cached is not None and sha(cached[0]) == provenance["cache_response_sha256"], "cached_response_sha_mismatch", location)
                        if cached is None:
                            continue
                        usage = strict_object(cached[1] or "{}")
                        check(usage.get("finish_reason") != "length", "truncated_teacher_cache", location)
                        if not check(valid_teacher(cached[0]), "invalid_raw_teacher_payload", location):
                            continue
                        teacher = parse_extraction(cached[0])
                        check(not teacher.errors and teacher.invalid_items == 0, "invalid_teacher_payload", location)
                        check(not teacher.extraction.controls, "unsupported_control_targets", location)
                        expected = ChunkExtraction(materials=list(teacher.extraction.materials))
                        for material in expected.materials:
                            matches = exact_quote_chunk_ids(material.evidence_quote, batch.chunks)
                            mention = " ".join(material.mention.split())
                            located = next((chunk for chunk in batch.chunks if chunk.chunk_id in matches), None)
                            check(len(matches) == 1 and bool(mention) and located is not None
                                  and re.search(r"(?<![\w-])" + re.escape(mention) + r"(?![\w-])",
                                                " ".join(normalize_scientific_text(located.text).split())) is not None,
                                  "material_source_not_unique_or_mention_missing", location)
                        for item in teacher.extraction.measurements:
                            if item.unit != CANONICAL_UNITS[item.property]:
                                continue
                            value, _ = normalize_value(item.property, item.value, item.unit)
                            status = ground_value(item.value, item.evidence_quote, batch.chunks).status
                            if status != "pass" and value != item.value:
                                status = ground_value(value, item.evidence_quote, batch.chunks).status
                            if status == "pass":
                                expected.measurements.append(item)
                        if not check(valid_teacher(target_text, allow_fence=False), "invalid_raw_target_payload", location):
                            continue
                        target = ChunkExtraction.model_validate_json(target_text)
                        check(target.model_dump(mode="json") == expected.model_dump(mode="json"), "target_not_filtered_teacher", location)
                        if not target.materials and not target.measurements:
                            counts["native_empty_targets"] += 1
                            check(not teacher.extraction.materials and not teacher.extraction.measurements, "filtered_failure_as_empty", location)
                        counts["material_targets_source_located_claim_unassessed"] += len(target.materials)
                        counts["measurement_targets_value_grounded_semantics_unassessed"] += len(target.measurements)
                    except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError) as exc:
                        check(False, f"row_audit_exception:{type(exc).__name__}:{str(exc)[:120]}", location)
                check(len(examples) == summary[split], "summary_example_count", split)
            check(not split_ids["train"] & split_ids["val"], "paper_split_leak")
            check(not split_hashes["train"] & split_hashes["val"], "pdf_split_leak")
            check(not split_users["train"] & split_users["val"], "exact_prompt_split_leak")
            groups = split_hashes["train"] | split_hashes["val"]
            fraction = manifest["source_config"]["val_fraction"]
            check(type(fraction) in (int, float) and math.isfinite(fraction) and 0 < fraction < 1,
                  "invalid_validation_fraction")
            check(len(split_hashes["val"]) == max(1, round(len(groups) * fraction)), "validation_fraction_group_count")
            for split in ("train", "val"):
                check(sorted(split_ids[split]) == sorted(split_manifest[f"{split}_paper_ids"]), "split_manifest_papers", split)
                check(sorted(split_hashes[split]) == sorted(split_manifest[f"{split}_sha256"]), "split_manifest_pdf_hashes", split)
            check(summary["batches_seen"] == counts["source_batches"], "summary_source_batch_count")
            check(summary["items_kept"] == counts["measurement_targets_value_grounded_semantics_unassessed"], "summary_target_count")
        finally:
            connection.close()
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, sqlite3.Error) as exc:
        check(False, f"audit_input_exception:{type(exc).__name__}:{str(exc)[:180]}")
    report["counts"] = dict(counts)
    report["technical_pass"] = report["errors_n"] == 0
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--registry", type=Path, default=PROJECT_ROOT / "data/processed/corpus_registry.jsonl")
    parser.add_argument("--gold-papers", type=Path, default=PROJECT_ROOT / "data/gold/papers.csv")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out_dir.resolve().is_relative_to(args.data_dir.resolve()):
        parser.error("audit output must be outside the candidate data directory")
    if args.out_dir.exists() and any(args.out_dir.iterdir()):
        parser.error("audit output directory must be empty")
    report = audit_sft(args.data_dir, args.cache, args.registry, args.gold_papers)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "audit.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["technical_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
