"""Export auditable, unapproved SFT candidates from the local teacher cache (R7).

No model calls or training are performed. Gold PDFs and all registry SHA aliases are
excluded. Training files contain messages only; separate sidecars bind every byte line
to its paper, cached response, replay configuration and candidate-only provenance.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

POLICY_VERSION = "r7_source_candidate_v2"
CANDIDATE_STATUS = {
    "policy_version": POLICY_VERSION, "artifact_status": "candidate_only",
    "quality_certified": False, "training_authorized": False,
    "claim_support": "not_assessed", "condition_support": "not_assessed",
    "material_claim_support": "not_assessed",
}


class ReadOnlyResponseCache:
    """Short autocommit reads, with no schema/write lock on the live teacher cache."""

    def __init__(self, path: Path) -> None:
        self.connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)

    def get(self, key: str) -> tuple[str, dict] | None:
        row = self.connection.execute("SELECT content, usage FROM responses WHERE key = ?", (key,)).fetchone()
        return (row[0], json.loads(row[1] or "{}")) if row else None

    def close(self) -> None:
        self.connection.close()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def _canonical_sha256(value: Any) -> str:
    return _sha256(json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8"))


def _object(text: str) -> dict:
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError(f"non-finite JSON constant: {value}")

    value = json.loads(text, object_pairs_hook=unique_object, parse_constant=invalid_constant)
    if not isinstance(value, dict):
        raise ValueError("JSON metadata rows must be objects")
    return value


def _jsonl(data: bytes) -> list[dict]:
    return [_object(line) for line in data.decode("utf-8").splitlines() if line.strip()]


def _path(value: object, field: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError(f"snapshot {field} must be a nonempty path")
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _snapshot_papers(rows: list[dict], selected_ids: list[str], settings, prompt_sha256: str):
    from backend.infrastructure.ingestion.llm_extraction.runner import PaperInput

    snapshots = {}
    for row in rows:
        paper_id = row.get("paper_id")
        if not isinstance(paper_id, str) or not paper_id:
            raise ValueError("snapshot paper_id must be nonempty")
        if paper_id in snapshots:
            raise ValueError(f"duplicate snapshot paper_id: {paper_id}")
        snapshots[paper_id] = row
    missing = sorted(set(selected_ids) - snapshots.keys())
    if missing:
        raise ValueError(f"input snapshot does not cover selected papers: {missing}")
    papers = []
    manifests: dict[Path, tuple[str, dict]] = {}
    for paper_id in selected_ids:
        row = snapshots[paper_id]
        config = row.get("replay_config")
        if not isinstance(config, dict):
            raise ValueError(f"{paper_id}: missing replay_config")
        if config.get("model") != settings.model or config.get("prompt_version") != settings.prompt_version:
            raise ValueError(f"{paper_id}: snapshot model/prompt differs from selected teacher configuration")
        budget, modalities = config.get("batch_char_budget"), config.get("modalities")
        if type(budget) is not int or budget <= 0:
            raise ValueError(f"{paper_id}: invalid snapshot batch_char_budget")
        if (
            not isinstance(modalities, list) or not modalities
            or any(not isinstance(value, str) for value in modalities)
            or len(set(modalities)) != len(modalities)
            or set(modalities) - {"text", "table", "caption"}
        ):
            raise ValueError(f"{paper_id}: invalid snapshot modalities")
        if row.get("system_prompt_sha256") != prompt_sha256:
            raise ValueError(f"{paper_id}: system_prompt SHA mismatch")
        keys = row.get("cache_keys")
        if not isinstance(keys, list) or any(not isinstance(key, str) or not key for key in keys):
            raise ValueError(f"{paper_id}: invalid snapshot cache_keys")
        markdown_path = _path(row.get("markdown_path"), "markdown_path")
        markdown = markdown_path.read_bytes()
        if _sha256(markdown) != row.get("markdown_sha256"):
            raise ValueError(f"{paper_id}: markdown SHA mismatch")
        manifest_path = _path(row.get("source_manifest"), "source_manifest")
        if manifest_path not in manifests:
            raw_manifest = manifest_path.read_bytes()
            manifests[manifest_path] = (_sha256(raw_manifest), _object(raw_manifest.decode("utf-8")))
        manifest_sha256, manifest = manifests[manifest_path]
        if manifest_sha256 != row.get("source_manifest_sha256"):
            raise ValueError(f"{paper_id}: source_manifest SHA mismatch")
        if manifest.get("model") != config["model"] or manifest.get("prompt_version") != config["prompt_version"]:
            raise ValueError(f"{paper_id}: source_manifest model/prompt mismatch")
        if paper_id not in manifest.get("paper_ids", []):
            raise ValueError(f"{paper_id}: paper absent from source_manifest")
        if any(failure.get("paper_id") == paper_id for failure in manifest.get("failed_papers", [])):
            raise ValueError(f"{paper_id}: source_manifest marks this paper failed")
        if row.get("runtime_from_source") is True and (
            not isinstance(manifest.get("runtime"), dict)
            or manifest["runtime"].get("batch_char_budget") != budget
        ):
            raise ValueError(f"{paper_id}: source_manifest replay budget mismatch")
        if manifest.get("modalities") is not None and set(manifest["modalities"]) != set(modalities):
            raise ValueError(f"{paper_id}: source_manifest modalities mismatch")
        title = row.get("title")
        if not isinstance(title, str):
            raise ValueError(f"{paper_id}: snapshot title must be a string")
        papers.append(PaperInput(paper_id, markdown.decode("utf-8", errors="replace"), title))
    return papers, {paper_id: snapshots[paper_id] for paper_id in selected_ids}


def _dataset_registration(file_name: str) -> dict:
    return {
        "file_name": file_name, "formatting": "sharegpt", "columns": {"messages": "messages"},
        "tags": {"role_tag": "role", "content_tag": "content", "user_tag": "user",
                 "assistant_tag": "assistant", "system_tag": "system"},
    }


def _check_destination(out_dir: Path) -> None:
    if out_dir.is_symlink() or out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
        raise ValueError(f"refusing to overwrite a nonempty or non-independent output directory: {out_dir}")


def _validate_examples(examples: list[dict], hashes: dict[str, str], gold_ids: set[str], replay_source: str) -> None:
    from backend.infrastructure.ingestion.llm_extraction.distill import assert_no_gold_leak

    assert_no_gold_leak(examples, gold_ids, paper_sha256=hashes)
    required = {
        "paper_id", "source_sha256", "batch_id", "input_chunk_ids", "chunks",
        "source_markdown_text_sha256", "cache_key", "cache_response_sha256",
        "system_prompt_sha256", "user_prompt_sha256", "target_sha256",
        "policy_version", "claim_support", "artifact_status", "replay_source",
    }
    identifiers = set()
    for example in examples:
        identifier = example.get("example_id")
        if not isinstance(identifier, str) or not identifier or identifier in identifiers:
            raise ValueError("missing or duplicate example_id")
        identifiers.add(identifier)
        provenance = example.get("provenance")
        if not isinstance(provenance, dict) or required - provenance.keys():
            raise ValueError(f"{identifier}: incomplete example provenance")
        for field in ("paper_id", "source_sha256", "batch_id"):
            if not example.get(field) or provenance.get(field) != example[field]:
                raise ValueError(f"{identifier}: inconsistent {field} provenance")
        expected_sha256 = hashes.get(example["paper_id"], "").strip().lower()
        if not expected_sha256 or example["source_sha256"] != expected_sha256:
            raise ValueError(f"{identifier}: source PDF SHA does not match registry")
        if (
            provenance["policy_version"] != POLICY_VERSION or provenance["artifact_status"] != "candidate_only"
            or provenance["claim_support"] != "not_assessed" or provenance["replay_source"] != replay_source
        ):
            raise ValueError(f"{identifier}: provenance authorization/support gate mismatch")
        messages = example.get("messages")
        if (
            not isinstance(messages, list) or len(messages) != 3
            or [message.get("role") for message in messages if isinstance(message, dict)]
            != ["system", "user", "assistant"]
            or any(not isinstance(message.get("content"), str) for message in messages)
        ):
            raise ValueError(f"{identifier}: invalid messages payload")
        for field, index in (("system_prompt_sha256", 0), ("user_prompt_sha256", 1), ("target_sha256", 2)):
            if provenance[field] != _sha256(messages[index]["content"].encode("utf-8")):
                raise ValueError(f"{identifier}: {field} does not bind exported messages")


def _split_artifacts(name: str, rows: list[dict]) -> dict[str, bytes]:
    data_lines, provenance_lines = [], []
    for line_number, row in enumerate(rows, start=1):
        data = json.dumps({"messages": row["messages"]}, ensure_ascii=False, allow_nan=False).encode("utf-8")
        sidecar = {
            "line_number": line_number, "data_line_sha256": _sha256(data), "example_id": row["example_id"],
            "paper_id": row["paper_id"], "source_sha256": row["source_sha256"], "batch_id": row["batch_id"],
            "provenance": row["provenance"],
        }
        data_lines.append(data + b"\n")
        provenance_lines.append(json.dumps(sidecar, ensure_ascii=False, sort_keys=True, allow_nan=False).encode() + b"\n")
    return {f"{name}.jsonl": b"".join(data_lines), f"{name}.provenance.jsonl": b"".join(provenance_lines)}


def _publish(out_dir: Path, artifacts: dict[str, bytes]) -> None:
    """Publish the complete candidate directory by one rename; clean any failed staging."""
    _check_destination(out_dir)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.staging-", dir=out_dir.parent))
    try:
        for name, content in artifacts.items():
            (staging / name).write_bytes(content)
        _check_destination(out_dir)
        if out_dir.exists():
            out_dir.rmdir()
        staging.rename(out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out-dir", default=str(PROJECT_ROOT / "training/lora/data"))
    parser.add_argument("--input-snapshot", type=Path, default=None, help="frozen R4b input_snapshot.jsonl")
    parser.add_argument("--model", default=None, help="teacher model used for the cached outputs")
    parser.add_argument("--prompt-version", default=None, help="frozen teacher prompt version used in the cache")
    parser.add_argument("--val-fraction", type=float, default=0.05)
    args = parser.parse_args(argv)
    if not 0 < args.val_fraction < 1:
        parser.error("--val-fraction must be between 0 and 1")

    from backend.infrastructure.ingestion.llm_extraction import runner
    from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
    from backend.infrastructure.ingestion.llm_extraction.distill import (
        build_sft_examples,
        split_by_paper,
    )
    from scripts.extract_llm import resolve_papers

    out_dir = Path(args.out_dir).absolute()
    try:
        _check_destination(out_dir)
        settings = ExtractionSettings(_env_file=str(PROJECT_ROOT / ".env"))  # type: ignore[call-arg]
        settings = settings.model_copy(update={
            key: value for key, value in {"model": args.model, "prompt_version": args.prompt_version}.items()
            if value is not None
        })
        registry_path = PROJECT_ROOT / "data/processed/corpus_registry.jsonl"
        gold_path = PROJECT_ROOT / "data/gold/papers.csv"
        registry_bytes, gold_bytes = registry_path.read_bytes(), gold_path.read_bytes()
        registry = _jsonl(registry_bytes)
        ids = [row.get("paper_id") for row in registry]
        if any(not isinstance(paper_id, str) or not paper_id for paper_id in ids) or len(set(ids)) != len(ids):
            raise ValueError("registry has missing or duplicate paper_id")
        gold_rows = list(csv.DictReader(io.StringIO(gold_bytes.decode("utf-8-sig"))))
        gold_ids = {row["paper_id"] for row in gold_rows}
        if not gold_ids or "" in gold_ids or len(gold_rows) != len(gold_ids):
            raise ValueError("gold paper list must contain unique, nonempty paper ids")
        hashes = {row["paper_id"]: str(row.get("sha256") or "").strip().lower() for row in registry}
        missing_gold = sorted(paper_id for paper_id in gold_ids if not hashes.get(paper_id))
        if missing_gold:
            raise ValueError(f"registry is missing gold PDF SHA256; alias leakage cannot be excluded: {missing_gold}")
        selected_ids = [row["paper_id"] for row in registry if not row.get("duplicate_of")
                        and row.get("parse_status") == "done" and row.get("screen_label") == "cathode_research"]
        if not selected_ids:
            raise ValueError("no eligible original-research papers selected")
        if any(not hashes[paper_id] for paper_id in selected_ids):
            raise ValueError("selected registry papers require source PDF SHA256")
        prompt_path = Path(runner.__file__).parent / "prompts" / f"{settings.prompt_version}.md"
        prompt_bytes = prompt_path.read_bytes()
        prompt_sha256 = _sha256(runner.load_prompt(settings.prompt_version).encode("utf-8"))
        snapshot_bytes, replay_snapshots = None, None
        if args.input_snapshot is not None:
            snapshot_path = args.input_snapshot.resolve()
            snapshot_bytes = snapshot_path.read_bytes()
            papers, replay_snapshots = _snapshot_papers(
                _jsonl(snapshot_bytes), selected_ids, settings, prompt_sha256,
            )
        else:
            papers = resolve_papers(argparse.Namespace(
                paper=selected_ids, gold_split=None, all_mineru=False, limit=0,
            ))
            if {paper.paper_id for paper in papers} != set(selected_ids):
                raise ValueError("selected registry papers do not all have local Markdown")
        replay_source = "input_snapshot" if replay_snapshots is not None else "global_settings"
        with closing(ReadOnlyResponseCache(PROJECT_ROOT / settings.cache_path)) as cache:
            examples, stats = build_sft_examples(
                papers, settings, cache, gold_paper_ids=gold_ids, paper_sha256=hashes,
                replay_snapshots=replay_snapshots,
            )
        _validate_examples(examples, hashes, gold_ids, replay_source)
        train, val = split_by_paper(examples, val_fraction=args.val_fraction)
        if not train or not val:
            raise ValueError("cached examples from at least two source PDFs are needed for separate train/validation data")
        train_papers, val_papers = sorted({row["paper_id"] for row in train}), sorted({row["paper_id"] for row in val})
        train_hashes, val_hashes = sorted({row["source_sha256"] for row in train}), sorted({row["source_sha256"] for row in val})
        if set(train_papers) & set(val_papers) or set(train_hashes) & set(val_hashes) or len(train) + len(val) != len(examples):
            raise ValueError("training/validation split lost rows or crosses source PDF groups")
        source_config = {
            "model": settings.model, "prompt_version": settings.prompt_version,
            "global_batch_char_budget": settings.batch_char_budget,
            "global_modalities": ["caption", "table", "text"], "cache_path": settings.cache_path,
            "system_prompt_sha256": prompt_sha256, "val_fraction": args.val_fraction,
            "policy_version": POLICY_VERSION, "replay_source": replay_source,
            "input_snapshot_sha256": _sha256(snapshot_bytes) if snapshot_bytes is not None else None,
        }
        config_sha256 = _canonical_sha256(source_config)
        common = {
            **CANDIDATE_STATUS, "source_config_sha256": config_sha256, "replay_source": replay_source,
            "input_snapshot_sha256": source_config["input_snapshot_sha256"],
        }
        split_manifest = {
            **common, "train_paper_ids": train_papers, "val_paper_ids": val_papers,
            "train_sha256": train_hashes, "val_sha256": val_hashes,
            "excluded_gold_paper_ids": sorted(gold_ids),
            "excluded_gold_sha256": sorted({hashes[paper_id] for paper_id in gold_ids}),
        }
        summary = {
            **{key: value for key, value in vars(stats).items() if key != "paper_ids"}, **common,
            "selected_papers": len(papers), "papers_with_examples": len(stats.paper_ids),
            "train": len(train), "val": len(val), "train_papers": len(train_papers), "val_papers": len(val_papers),
            "teacher": settings.model, "prompt_version": settings.prompt_version,
            "postprocess_version": runner.POSTPROCESS_VERSION,
            "gold_paper_count": len(gold_ids), "gold_sha256_count": len({hashes[paper_id] for paper_id in gold_ids}),
        }
        artifacts = {
            **_split_artifacts("train", train), **_split_artifacts("val", val),
            "dataset_info.json": _json_bytes({
                "sib_extract": _dataset_registration("train.jsonl"),
                "sib_extract_val": _dataset_registration("val.jsonl"),
            }),
            "split_manifest.json": _json_bytes(split_manifest), "data_summary.json": _json_bytes(summary),
        }
        source_inputs = {
            "registry": {"path": str(registry_path.resolve()), "sha256": _sha256(registry_bytes)},
            "gold_papers": {"path": str(gold_path.resolve()), "sha256": _sha256(gold_bytes)},
            "system_prompt": {"path": str(prompt_path.resolve()), "sha256": _sha256(prompt_bytes)},
        }
        if snapshot_bytes is not None:
            artifacts["input_snapshot.jsonl"] = snapshot_bytes
            source_inputs["input_snapshot"] = {"path": str(snapshot_path), "sha256": _sha256(snapshot_bytes)}
        file_manifest = {
            "schema_version": "r7_candidate_export_v1", "source_inputs": source_inputs,
            "source_config": source_config, "source_config_sha256": config_sha256,
            "files": {
                name: {"sha256": _sha256(content),
                       "row_count": len(content.splitlines()) if name.endswith(".jsonl") else None}
                for name, content in sorted(artifacts.items())
            },
        }
        artifacts["file_manifest.json"] = _json_bytes(file_manifest)
        _publish(out_dir, artifacts)
    except (ValueError, OSError, sqlite3.Error, RuntimeError) as error:
        parser.error(str(error))
    print(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
