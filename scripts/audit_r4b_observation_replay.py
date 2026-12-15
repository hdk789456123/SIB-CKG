"""Replay cached extraction responses into paper-scoped observation sidecars.

This is an offline provenance audit. It never constructs a network client and it keeps
legacy merged material rows separate from per-chunk cache-replay candidates.

Example:
    python scripts/audit_r4b_observation_replay.py \
      --source-run outputs/overnight/20261213-130205/selected_run
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import time
from collections import Counter
from dataclasses import fields
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache, cache_key
from backend.infrastructure.ingestion.llm_extraction.client import CacheOnlyClient
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings
from backend.infrastructure.ingestion.llm_extraction.provenance import legacy_observation
from backend.infrastructure.ingestion.llm_extraction.router import pack_batches, route_paper
from backend.infrastructure.ingestion.llm_extraction.runner import (
    ExtractionRunner,
    PaperInput,
    RunStats,
    build_user_prompt,
    load_prompt,
    write_run_outputs,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import MaterialObservationRecord
from scripts.extract_llm import _implementation_fingerprint, _titles


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _legacy_observation(row: dict) -> MaterialObservationRecord:
    return MaterialObservationRecord.model_validate(legacy_observation(row))


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source-run", type=Path, required=True, help="complete selected run to preserve as legacy input")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    source_run = args.source_run if args.source_run.is_absolute() else PROJECT_ROOT / args.source_run
    source_run = source_run.resolve()
    for name in ("manifest.json", "materials.jsonl"):
        if not (source_run / name).is_file():
            parser.error(f"source run is missing {name}: {source_run}")
    source_manifest = json.loads((source_run / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(source_manifest, dict) or not isinstance(source_manifest.get("paper_ids"), list):
        parser.error(f"source run has no valid paper_ids manifest: {source_run}")
    source_papers = [str(paper_id) for paper_id in source_manifest["paper_ids"]]

    settings = ExtractionSettings(_env_file=str(PROJECT_ROOT / ".env"))
    cache_path = Path(settings.cache_path)
    if not cache_path.is_absolute():
        cache_path = PROJECT_ROOT / cache_path
    if not cache_path.is_file():
        parser.error(f"configured response cache does not exist: {cache_path}")
    output_dir = args.output_dir or (
        PROJECT_ROOT / "outputs/audit" / f"{time.strftime('%Y%m%d')}-r4b-observation-replay-{time.strftime('%H%M%S')}"
    )
    if not output_dir.is_absolute():
        output_dir = PROJECT_ROOT / output_dir
    output_dir = output_dir.resolve()
    if output_dir.exists():
        parser.error(f"refusing to overwrite existing output directory: {output_dir}")
    output_dir.mkdir(parents=True)

    titles = _titles()
    papers: list[PaperInput] = []
    mineru_dir = PROJECT_ROOT / "data/processed/mineru"
    missing_markdown: list[str] = []
    input_snapshots = []
    groups = {}
    for paper_id in source_papers:
        matches = sorted(mineru_dir.glob(f"{paper_id}_*/full.md"))
        if not matches:
            missing_markdown.append(paper_id)
            continue
        paper = PaperInput(
            paper_id, matches[0].read_text(encoding="utf-8", errors="replace"), titles.get(paper_id, "")
        )
        papers.append(paper)
        source_dir = Path(source_manifest.get("paper_sources", {}).get(paper_id, source_run))
        source_path = source_dir / "manifest.json"
        original = json.loads(source_path.read_text(encoding="utf-8")) if source_path.is_file() else {}
        runtime = original.get("runtime") or {}
        overrides = {
            "model": original.get("model") or settings.model,
            "prompt_version": original.get("prompt_version") or settings.prompt_version,
            "batch_char_budget": runtime.get("batch_char_budget", settings.batch_char_budget),
        }
        replay_settings = settings.model_copy(update=overrides)
        modalities = frozenset(original.get("modalities") or ["text", "table", "caption"])
        config_key = json.dumps({**overrides, "modalities": sorted(modalities)}, sort_keys=True)
        if config_key not in groups:
            groups[config_key] = (replay_settings, modalities, [])
        groups[config_key][2].append(paper)
        routing = route_paper(paper_id, paper.markdown, title=paper.title)
        batches = pack_batches(
            paper_id, [chunk for chunk in routing.chunks if chunk.modality in modalities],
            char_budget=replay_settings.batch_char_budget,
        )
        prompt = load_prompt(replay_settings.prompt_version)
        input_snapshots.append({
            "paper_id": paper_id,
            "markdown_path": str(matches[0]),
            "markdown_sha256": hashlib.sha256(matches[0].read_bytes()).hexdigest(),
            "title": paper.title,
            "source_manifest": str(source_path),
            "source_manifest_sha256": hashlib.sha256(source_path.read_bytes()).hexdigest() if source_path.is_file() else None,
            "system_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "replay_config": json.loads(config_key),
            "runtime_from_source": bool(runtime),
            "cache_keys": [cache_key(replay_settings.model, replay_settings.prompt_version,
                                     prompt, build_user_prompt(routing.context, batch)) for batch in batches],
        })

    _write_jsonl(output_dir / "input_snapshot.jsonl", input_snapshots)
    cache_sha256 = hashlib.sha256(cache_path.read_bytes()).hexdigest()
    cache = ResponseCache(cache_path, read_only=True)
    stats = RunStats()
    group_stats = []

    async def replay():
        results = []
        for replay_settings, modalities, group_papers in groups.values():
            runner = ExtractionRunner(
                CacheOnlyClient(), replay_settings, cache=cache, run_id=output_dir.name, modalities=modalities,
            )
            results.extend(await runner.run(group_papers))
            group_stats.append({
                "model": replay_settings.model, "prompt_version": replay_settings.prompt_version,
                "batch_char_budget": replay_settings.batch_char_budget, "modalities": sorted(modalities),
                **runner.stats.as_dict(replay_settings),
            })
            for item in fields(RunStats):
                value = getattr(runner.stats, item.name)
                current = getattr(stats, item.name)
                if isinstance(value, Counter):
                    current.update(value)
                elif isinstance(value, list):
                    current.extend(value)
                else:
                    setattr(stats, item.name, current + value)
        return results

    try:
        results = asyncio.run(replay())
    finally:
        cache.close()

    cache_run_dir = output_dir / "cache_replay"
    write_run_outputs(
        cache_run_dir,
        results,
        {
            "run_id": output_dir.name,
            "stage": "R4b-material-observation-cache-replay",
            "source_run": str(source_run),
            "cache_only": True,
            "replay_groups": group_stats,
            "paper_ids": [paper.paper_id for paper in papers],
            **stats.as_dict(settings),
            "postprocess_version": "r4b_observation_audit_v1",
            "eligible_for_r2_source_selection": False,
        },
    )

    legacy_rows = [_legacy_observation(row).model_dump(mode="json") for row in _jsonl(source_run / "materials.jsonl")]
    _write_jsonl(output_dir / "legacy_material_observations.jsonl", legacy_rows)
    all_material_observations = [row for result in results for row in result.material_observations]
    all_control_observations = [row for result in results for row in result.control_observations]
    quote_status = {}
    for row in all_material_observations:
        quote_status[row.source_match_status] = quote_status.get(row.source_match_status, 0) + 1

    report = {
        "stage": "R4b-material-observation-cache-replay",
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source_run": str(source_run),
        "groups": group_stats,
        "implementation_sha256": _implementation_fingerprint(),
        "audit_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cache_sha256_before": cache_sha256,
        "cache_sha256_after": hashlib.sha256(cache_path.read_bytes()).hexdigest(),
        "input_snapshot_sha256": hashlib.sha256((output_dir / "input_snapshot.jsonl").read_bytes()).hexdigest(),
        "source_materials_sha256": hashlib.sha256((source_run / "materials.jsonl").read_bytes()).hexdigest(),
        "replay_input_contract": "current_markdown_and_title_with_original_batch_parameters_when_recorded",
        "cache_only": True,
        "api_calls": stats.api_calls,
        "source_papers": len(source_papers),
        "papers_with_markdown": len(papers),
        "missing_markdown_papers": missing_markdown,
        "cache_batches": stats.batches,
        "cache_hits": stats.cache_hits,
        "missing_or_invalid_cache_batches": stats.cache_misses + stats.cache_invalid,
        "failed_papers": stats.failed_papers,
        "cache_replay_material_observations": len(all_material_observations),
        "cache_replay_quote_location_status": quote_status,
        "cache_replay_control_observations": len(all_control_observations),
        "legacy_material_observations": len(legacy_rows),
        "claim_validation": "not_performed",
        "recommendation_ready": False,
        "notes": [
            "Exact quote location is only a source locator; it does not verify that the quote supports a dopant claim.",
            "Legacy merged material rows have no recoverable chunk or field-level grounding and remain unverified.",
            "No dopant entry is not evidence of an explicit undoped control; only explicit controls from a future prompt contract are emitted.",
            "Cache misses are recorded as incomplete; this replay does not certify corpus completeness or recommendation quality.",
        ],
    }
    (output_dir / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in (
        "source_papers", "cache_batches", "cache_hits", "missing_or_invalid_cache_batches",
        "cache_replay_material_observations", "cache_replay_quote_location_status",
        "cache_replay_control_observations", "legacy_material_observations", "api_calls",
    )}, ensure_ascii=False, indent=2))
    print(f"audit: {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
