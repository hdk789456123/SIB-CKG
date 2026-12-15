"""Measure frozen R2 routed input and cached usage without calling a model.

Character retention is not provider-token or monetary savings. No unrouted API
baseline is run; historical cache usage excludes unknown failed/retried requests.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.figures import _rename_new_directory
from backend.infrastructure.ingestion.llm_extraction.cache import cache_key
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches, route_paper
from backend.infrastructure.ingestion.llm_extraction.runner import PROMPT_DIR, build_user_prompt


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _object(text: str) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid(value):
        raise ValueError(f"invalid JSON constant: {value}")

    value = json.loads(text, object_pairs_hook=unique, parse_constant=invalid)
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def _verified(path: Path, expected: str, inputs: dict[str, str]) -> bytes:
    data = path.read_bytes()
    if _sha(data) != expected:
        raise ValueError(f"input SHA mismatch: {path.name}")
    inputs[str(path.resolve())] = expected
    return data


def _token_count(usage: dict, name: str) -> int | None:
    value = usage.get(name)
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError(f"invalid cached {name}")
    return value


def analyze(snapshot: Path, expected_sha: str, cache_path: Path, expected_papers: int) -> tuple[dict, list[dict], list[dict]]:
    if type(expected_papers) is not int or expected_papers <= 0:
        raise ValueError("expected_papers must be positive")
    inputs: dict[str, str] = {}
    content = _verified(snapshot, expected_sha, inputs)
    source_rows = [_object(line) for line in content.decode("utf-8").splitlines() if line.strip()]
    paper_ids = [row.get("paper_id") for row in source_rows]
    if (len(source_rows) != expected_papers or any(not isinstance(p, str) or not p.strip() for p in paper_ids)
            or len(set(paper_ids)) != len(paper_ids)):
        raise ValueError("snapshot paper count/identity mismatch")
    cache_sha = _sha(cache_path.read_bytes())
    connection = sqlite3.connect(cache_path.resolve().as_uri() + "?mode=ro", uri=True)
    papers, batches = [], []
    unique_usage: dict[str, tuple[int | None, int | None]] = {}
    try:
        for source in source_rows:
            paper_id = source["paper_id"]
            config = source["replay_config"]
            budget, modalities = config["batch_char_budget"], config["modalities"]
            if type(budget) is not int or budget <= 0 or not isinstance(modalities, list) or not modalities:
                raise ValueError("invalid routing configuration")
            if len(modalities) != len(set(modalities)) or set(modalities) - {"text", "table", "caption"}:
                raise ValueError("invalid routing modalities")
            version, model = config["prompt_version"], config["model"]
            if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", version) or not isinstance(model, str) or not model:
                raise ValueError("invalid model/prompt identity")
            prompt_path = PROMPT_DIR / f"{version}.md"
            system = _verified(prompt_path, source["system_prompt_sha256"], inputs).decode("utf-8")
            manifest = _object(_verified(
                Path(source["source_manifest"]), source["source_manifest_sha256"], inputs,
            ).decode("utf-8"))
            if paper_id not in manifest.get("paper_ids", []) or manifest.get("model") != model or manifest.get("prompt_version") != version:
                raise ValueError("source manifest does not match paper/model/prompt")
            if sorted(manifest.get("modalities", [])) != sorted(modalities):
                raise ValueError("source manifest modalities mismatch")
            runtime = manifest.get("runtime") or {}
            if not isinstance(runtime, dict):
                raise ValueError("invalid source runtime metadata")
            if "batch_char_budget" in runtime and (
                type(runtime["batch_char_budget"]) is not int or runtime["batch_char_budget"] != budget
            ):
                raise ValueError("source manifest budget mismatch")
            if type(source.get("runtime_from_source")) is not bool:
                raise ValueError("runtime_from_source must be explicit boolean")
            if source["runtime_from_source"] != bool(runtime):
                raise ValueError("source runtime origin flag mismatch")
            raw = _verified(Path(source["markdown_path"]), source["markdown_sha256"], inputs)
            try:
                markdown, replaced = raw.decode("utf-8"), False
            except UnicodeDecodeError:
                markdown, replaced = raw.decode("utf-8", errors="replace"), True
            routing = route_paper(paper_id, markdown, title=source["title"])
            chunks = [chunk for chunk in routing.chunks if chunk.modality in modalities]
            packed = pack_batches(paper_id, chunks, char_budget=budget)
            keys = []
            row: dict[str, Any] = {
                "paper_id": paper_id, "batch_char_budget": budget, "runtime_from_source": source["runtime_from_source"],
                "manifest_budget_explicit": "batch_char_budget" in runtime,
                "utf8_replacement_used": replaced, "raw_markdown_chars": len(markdown),
                "router_body_chars": routing.body_chars, "routed_chars": sum(len(chunk.text) for chunk in chunks),
                "batches": len(packed), "system_prompt_chars": len(system) * len(packed),
                "user_prompt_chars": 0, "batch_markup_chars": 0, "context_wrapper_chars": 0,
                "oversized_chunks": sum(len(chunk.text) > budget for chunk in chunks),
            }
            for index, batch in enumerate(packed):
                user = build_user_prompt(routing.context, batch)
                key = cache_key(model, version, system, user)
                keys.append(key)
                cached = connection.execute("SELECT model, prompt_version, usage FROM responses WHERE key = ?", (key,)).fetchone()
                if cached is None or cached[:2] != (model, version):
                    raise ValueError(f"cache missing or identity mismatch: {paper_id} batch {index}")
                usage = _object(cached[2] or "{}")
                tokens = (_token_count(usage, "prompt_tokens"), _token_count(usage, "completion_tokens"))
                if key in unique_usage and unique_usage[key] != tokens:
                    raise ValueError("cache usage changed during audit")
                unique_usage[key] = tokens
                chunk_chars = sum(len(chunk.text) for chunk in batch.chunks)
                item = {
                    "paper_id": paper_id, "batch_index": index, "cache_key": key,
                    "system_prompt_chars": len(system), "user_prompt_chars": len(user),
                    "routed_chars": chunk_chars, "batch_markup_chars": len(batch.text) - chunk_chars,
                    "context_wrapper_chars": len(user) - len(batch.text),
                    "prompt_tokens_recorded": tokens[0], "completion_tokens_recorded": tokens[1],
                }
                batches.append(item)
                for field in ("user_prompt_chars", "batch_markup_chars", "context_wrapper_chars"):
                    row[field] += item[field]
            if keys != source["cache_keys"]:
                raise ValueError(f"reconstructed cache keys differ: {paper_id}")
            row["routed_character_fraction"] = row["routed_chars"] / routing.body_chars if routing.body_chars else None
            row["input_payload_chars"] = row["system_prompt_chars"] + row["user_prompt_chars"]
            papers.append(row)
    finally:
        connection.close()
    if _sha(cache_path.read_bytes()) != cache_sha or any(_sha(Path(path).read_bytes()) != digest for path, digest in inputs.items()):
        raise ValueError("source inputs changed during audit")
    inputs[str(cache_path.resolve())] = cache_sha
    total_fields = ("raw_markdown_chars", "router_body_chars", "routed_chars", "batches", "system_prompt_chars",
                    "user_prompt_chars", "batch_markup_chars", "context_wrapper_chars", "input_payload_chars", "oversized_chunks")
    totals = {field: sum(row[field] for row in papers) for field in total_fields}
    denominator = totals["router_body_chars"]
    totals["routed_character_fraction"] = totals["routed_chars"] / denominator if denominator else None
    totals["character_reduction_fraction"] = 1 - totals["routed_chars"] / denominator if denominator else None
    totals["prompt_overhead_chars"] = totals["system_prompt_chars"] + totals["batch_markup_chars"] + totals["context_wrapper_chars"]
    assert totals["input_payload_chars"] == totals["routed_chars"] + totals["prompt_overhead_chars"]
    report = {
        "schema_version": "r2-routing-footprint-v1", "status": "completed_local_audit", "papers": len(papers),
        "custom_scale": expected_papers != 1934, "totals": totals,
        "snapshot_runtime_from_source_counts": dict(Counter(str(row["runtime_from_source"]) for row in papers)),
        "manifest_budget_explicit_counts": dict(Counter(str(row["manifest_budget_explicit"]) for row in papers)),
        "batch_budget_paper_counts": dict(Counter(str(row["batch_char_budget"]) for row in papers)),
        "unique_cache_keys": len(unique_usage), "duplicate_logical_cache_references": len(batches) - len(unique_usage),
        "unique_cache_usage": {
            "prompt_tokens_recorded": sum(t[0] for t in unique_usage.values() if t[0] is not None),
            "completion_tokens_recorded": sum(t[1] for t in unique_usage.values() if t[1] is not None),
            "keys_missing_prompt_usage": sum(t[0] is None for t in unique_usage.values()),
            "keys_missing_completion_usage": sum(t[1] is None for t in unique_usage.values()),
        },
        "source_reconstruction_exact": True, "source_sha256": inputs,
        "api_calls_during_audit": 0, "gpu_training": False, "full_text_baseline_run": False,
        "actual_provider_token_savings": None, "cost_savings_cny": None, "quality_certified": False,
        "limitations": ["Character reduction excludes repeated system/context/markup overhead.",
                        "Cached usage describes retained responses, not all historical attempts or invoices.",
                        "Budget origin absent from old manifests remains an explicitly reported snapshot assumption.",
                        "Routing recall and unrouted baseline token counts were not measured."],
    }
    return report, papers, batches


def publish(out_dir: Path, report: dict, papers: list[dict], batches: list[dict]) -> None:
    if out_dir.exists() or out_dir.is_symlink():
        raise FileExistsError("refusing to replace output directory")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        (staging / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        with (staging / "papers.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(papers[0]))
            writer.writeheader()
            writer.writerows(papers)
        (staging / "batches.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n" for row in batches))
        _rename_new_directory(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--snapshot-sha256", required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--expected-papers", type=int, default=1934)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report, papers, batches = analyze(args.snapshot, args.snapshot_sha256, args.cache, args.expected_papers)
        publish(args.out_dir, report, papers, batches)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        parser.exit(2, f"routing audit failed: {error}\n")
    print(json.dumps({"status": report["status"], "papers": report["papers"], "batches": len(batches)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
