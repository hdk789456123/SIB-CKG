"""Preview an explicit routing policy against a frozen R2 source snapshot, offline.

No model client, API key, download or extraction execution path is provided. Missing
cache entries become a not-submitted request plan; existing results stay untouched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.figures import _rename_new_directory
from backend.infrastructure.ingestion.llm_extraction.cache import cache_key
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches
from backend.infrastructure.ingestion.llm_extraction.routing_policy import (
    ROUTING_POLICIES,
    prepare_routing_input,
)
from backend.infrastructure.ingestion.llm_extraction.runner import build_user_prompt, load_prompt
from scripts.audit_routing_footprint import _object, analyze

CODE_FILES = (
    "scripts/preview_routing_policy.py", "scripts/audit_routing_footprint.py",
    "backend/infrastructure/ingestion/llm_extraction/router.py",
    "backend/infrastructure/ingestion/llm_extraction/section_routing.py",
    "backend/infrastructure/ingestion/llm_extraction/unit_markup.py",
    "backend/infrastructure/ingestion/llm_extraction/routing_policy.py",
    "backend/infrastructure/ingestion/llm_extraction/runner.py",
    "backend/infrastructure/ingestion/text_normalization.py",
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def preview(snapshot: Path, snapshot_sha: str, cache: Path, policy: str, expected_papers: int = 1934):
    if policy not in ROUTING_POLICIES:
        raise ValueError(f"unknown routing policy: {policy}")
    code_before = {name: _sha((PROJECT_ROOT / name).read_bytes()) for name in CODE_FILES}
    legacy, legacy_papers, _ = analyze(snapshot, snapshot_sha, cache, expected_papers)
    source_bytes = snapshot.read_bytes()
    if _sha(source_bytes) != snapshot_sha:
        raise ValueError("snapshot changed during preview")
    sources = [_object(line) for line in source_bytes.decode("utf-8").splitlines() if line.strip()]
    papers, requests = [], []
    connection = sqlite3.connect(cache.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        for source, previous in zip(sources, legacy_papers, strict=True):
            raw = Path(source["markdown_path"]).read_bytes()
            if _sha(raw) != source["markdown_sha256"]:
                raise ValueError("source changed during preview")
            prepared = prepare_routing_input(raw.decode("utf-8", errors="replace"), policy=policy)
            routed = prepared.route(source["paper_id"], title=source["title"])
            config = source["replay_config"]
            system = load_prompt(config["prompt_version"])
            if _sha(system.encode()) != source["system_prompt_sha256"]:
                raise ValueError("system prompt changed during preview")
            chunks = [c for c in routed.chunks if c.modality in config["modalities"]]
            packed = pack_batches(source["paper_id"], chunks, char_budget=config["batch_char_budget"])
            keys, hits = [], 0
            for index, batch in enumerate(packed):
                user = build_user_prompt(routed.context, batch)
                key = cache_key(config["model"], config["prompt_version"], system, user)
                cached = connection.execute("SELECT model,prompt_version FROM responses WHERE key=?", (key,)).fetchone()
                if cached and cached != (config["model"], config["prompt_version"]):
                    raise ValueError("cached model/prompt identity mismatch")
                hits += cached is not None
                keys.append(key)
                requests.append({
                    "paper_id": source["paper_id"], "batch_index": index, "routing_policy": policy,
                    "cache_key": key, "cache_status": "available" if cached else "missing",
                    "execution_status": "not_submitted", "source_snapshot_sha256": snapshot_sha,
                    "source_markdown_sha256": source["markdown_sha256"],
                    "source_manifest_sha256": source["source_manifest_sha256"],
                    "system_prompt_sha256": _sha(system.encode()), "user_prompt_sha256": _sha(user.encode()),
                    "input_chunk_ids": [c.chunk_id for c in batch.chunks],
                    "model": config["model"], "prompt_version": config["prompt_version"],
                    "batch_char_budget": config["batch_char_budget"],
                    "user_prompt_chars": len(user), "system_prompt_chars": len(system),
                })
            papers.append({
                "paper_id": source["paper_id"], "routing_policy": policy,
                "legacy_batches": previous["batches"], "candidate_batches": len(packed),
                "candidate_chunks": len(chunks), "candidate_cache_hits": hits,
                "candidate_cache_misses": len(packed) - hits,
                "candidate_keys": keys, "keys_changed": keys != source["cache_keys"],
                "prepared_text_sha256": _sha(prepared.text.encode()),
                "unit_replacement_offset_basis": "section_filtered_text",
                "unit_replacements": [asdict(r) for r in prepared.unit_replacements],
                "section_exclusions": [asdict(r) for r in prepared.sections.exclusions] if prepared.sections else [],
                "preserved_floats": [asdict(r) for r in prepared.sections.preserved_floats] if prepared.sections else [],
            })
    finally:
        connection.close()
    if any(_sha(Path(path).read_bytes()) != digest for path, digest in legacy["source_sha256"].items()):
        raise ValueError("source/cache changed during preview")
    if any(_sha((PROJECT_ROOT / path).read_bytes()) != digest for path, digest in code_before.items()):
        raise ValueError("implementation changed during preview")
    report = {
        "schema_version": "routing-policy-preview-v1", "policy": policy, "status": "candidate_preview",
        "custom_scale": expected_papers != 1934, "papers": len(papers),
        "legacy_batches": legacy["totals"]["batches"], "legacy_snapshot_verified": True,
        "candidate_batches": len(requests), "candidate_cache_hits": sum(p["candidate_cache_hits"] for p in papers),
        "candidate_cache_misses": sum(p["candidate_cache_misses"] for p in papers),
        "changed_key_papers": sum(p["keys_changed"] for p in papers),
        "zero_batch_papers": [p["paper_id"] for p in papers if p["candidate_batches"] == 0],
        "unit_replacements": sum(len(p["unit_replacements"]) for p in papers),
        "unit_changed_papers": sum(bool(p["unit_replacements"]) for p in papers),
        "api_calls": 0, "gpu_training": False, "quality_certified": False,
        "extraction_data_repaired": False, "production_default_changed": False,
        "implementation_sha256": code_before, "source_sha256": legacy["source_sha256"],
    }
    return report, papers, requests


def publish(out_dir: Path, report: dict, papers: list[dict], requests: list[dict]) -> None:
    if out_dir.exists() or out_dir.is_symlink():
        raise FileExistsError("refusing to replace output directory")
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        (staging / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        for name, rows in (("papers.jsonl", papers), ("requests.jsonl", requests)):
            (staging / name).write_text("".join(json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n" for r in rows))
        _rename_new_directory(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--snapshot-sha256", required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--policy", choices=ROUTING_POLICIES, required=True)
    parser.add_argument("--expected-papers", type=int, default=1934)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report, papers, requests = preview(args.snapshot, args.snapshot_sha256, args.cache, args.policy, args.expected_papers)
        publish(args.out_dir, report, papers, requests)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        parser.exit(2, f"routing preview failed: {error}\n")
    print(json.dumps({key: report[key] for key in (
        "policy", "papers", "candidate_batches", "candidate_cache_hits", "candidate_cache_misses", "zero_batch_papers",
    )}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
