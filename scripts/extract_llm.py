"""Run LLM structured extraction over MinerU papers (plan v2, R2).

Examples:
    # cost preview, no API calls
    python scripts/extract_llm.py --gold-split dev --dry-run
    # pilot on the 5 dev papers
    python scripts/extract_llm.py --gold-split dev --run-name pilot_dev
    # ablation B: body text only
    python scripts/extract_llm.py --gold-split test --modalities text --run-name abl_B_text
    # specific papers
    python scripts/extract_llm.py --paper P005 --paper P054
    # replay cached responses through current grounding/deduplication, with no API access
    python scripts/extract_llm.py --paper P005 --cache-only --run-name offline_preview

Outputs go to ``outputs/runs/<run_id>/``: predictions.jsonl (all), predictions_grounded.jsonl
(grounding=pass and plausible: ablation D), materials.jsonl and manifest.json.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.client import (  # noqa: E402
    CacheOnlyClient,
    ExtractionClient,
    OpenAICompatibleBackend,
)
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.router import (  # noqa: E402
    pack_batches,
    route_paper,
)
from backend.infrastructure.ingestion.llm_extraction.runner import (  # noqa: E402
    ExtractionRunner,
    PaperInput,
    build_user_prompt,
    load_prompt,
    write_run_outputs,
)

CHARS_PER_TOKEN = 3.5  # rough average for English scientific text


def _git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _implementation_fingerprint() -> str:
    """Identify the actual extraction code, including an uncommitted local checkout."""
    digest = hashlib.sha256()
    directory = PROJECT_ROOT / "backend/infrastructure/ingestion/llm_extraction"
    paths = sorted(directory.glob("*.py")) + [PROJECT_ROOT / "scripts/extract_llm.py"]
    for path in paths:
        digest.update(str(path.relative_to(PROJECT_ROOT)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _titles() -> dict[str, str]:
    path = PROJECT_ROOT / "outputs/paper/tables/literature_master.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {row["paper_id"]: row.get("title", "") for row in csv.DictReader(handle)}


def resolve_papers(args: argparse.Namespace) -> list[PaperInput]:
    mineru_dir = PROJECT_ROOT / "data/processed/mineru"
    ids: list[str] = list(args.paper)
    if args.gold_split:
        with (PROJECT_ROOT / "data/gold/papers.csv").open(encoding="utf-8-sig", newline="") as handle:
            ids += [
                row["paper_id"]
                for row in csv.DictReader(handle)
                if args.gold_split == "all" or row["split"] == args.gold_split
            ]
    if args.all_mineru:
        ids += sorted(path.name.split("_", 1)[0] for path in mineru_dir.iterdir() if path.is_dir())
    titles = _titles()
    papers: list[PaperInput] = []
    for paper_id in dict.fromkeys(ids):
        matches = sorted(mineru_dir.glob(f"{paper_id}_*/full.md"))
        if not matches:
            print(f"warning: no full.md for {paper_id}; skipped")
            continue
        papers.append(
            PaperInput(paper_id, matches[0].read_text(encoding="utf-8", errors="replace"), titles.get(paper_id, ""))
        )
    return papers[: args.limit] if args.limit else papers


def dry_run(papers: list[PaperInput], settings: ExtractionSettings, modalities: frozenset[str]) -> None:
    system_chars = len(load_prompt(settings.prompt_version))
    total_batches = total_chars = 0
    for paper in papers:
        routing = route_paper(paper.paper_id, paper.markdown, title=paper.title)
        chunks = [chunk for chunk in routing.chunks if chunk.modality in modalities]
        batches = pack_batches(paper.paper_id, chunks, char_budget=settings.batch_char_budget)
        chars = sum(len(build_user_prompt(routing.context, batch)) + system_chars for batch in batches)
        total_batches += len(batches)
        total_chars += chars
        print(f"{paper.paper_id}: chunks={len(chunks)} batches={len(batches)} routed={routing.routed_ratio:.0%}")
    tokens = total_chars / CHARS_PER_TOKEN
    print(
        f"\n{len(papers)} papers, {total_batches} calls, ~{tokens / 1e6:.2f}M input tokens "
        f"(+ output ~{total_batches * 800 / 1e6:.2f}M est.)"
    )
    if settings.price_input_per_mtok:
        cost = tokens / 1e6 * settings.price_input_per_mtok + total_batches * 800 / 1e6 * settings.price_output_per_mtok
        print(f"estimated cost ≈ ¥{cost:.2f}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--paper", action="append", default=[])
    parser.add_argument("--gold-split", choices=["dev", "test", "all"])
    parser.add_argument("--all-mineru", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--modalities", default="text,table,caption")
    parser.add_argument("--model", default=None, help="override EXTRACTION_MODEL")
    parser.add_argument("--prompt-version", default=None)
    parser.add_argument("--concurrency", type=int, default=None)
    parser.add_argument("--run-name", default="run")
    cache_mode = parser.add_mutually_exclusive_group()
    cache_mode.add_argument("--no-cache", action="store_true")
    cache_mode.add_argument("--cache-only", action="store_true", help="reprocess cached responses only; misses are marked incomplete without network calls")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    settings = ExtractionSettings(_env_file=str(PROJECT_ROOT / ".env"))  # type: ignore[call-arg]
    overrides = {
        key: value
        for key, value in {
            "model": args.model,
            "prompt_version": args.prompt_version,
            "concurrency": args.concurrency,
        }.items()
        if value is not None
    }
    settings = settings.model_copy(update=overrides)
    modalities = frozenset(item.strip() for item in args.modalities.split(",") if item.strip())

    papers = resolve_papers(args)
    if not papers:
        print("no papers selected (use --paper, --gold-split or --all-mineru)")
        return 1
    if args.dry_run:
        dry_run(papers, settings, modalities)
        return 0

    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}_{args.run_name}"
    implementation_sha256 = _implementation_fingerprint()
    cache = None if args.no_cache else ResponseCache(PROJECT_ROOT / settings.cache_path)
    client = CacheOnlyClient() if args.cache_only else ExtractionClient(
        OpenAICompatibleBackend(settings), max_retries=settings.max_retries
    )
    runner = ExtractionRunner(client, settings, cache=cache, run_id=run_id, modalities=modalities)

    started = time.time()
    results = asyncio.run(runner.run(papers))
    manifest = {
        "run_id": run_id,
        "stage": "R2-extraction",
        "git_commit": _git_commit(),
        "implementation_sha256": implementation_sha256,
        "cache_only": args.cache_only,
        "model": settings.model,
        "base_url": settings.base_url,
        "prompt_version": settings.prompt_version,
        "runtime": {
            "request_timeout_s": settings.request_timeout_s,
            "max_output_tokens": settings.max_output_tokens,
            "batch_char_budget": settings.batch_char_budget,
            "concurrency": settings.concurrency,
            "temperature": settings.temperature,
            "disable_thinking": settings.disable_thinking,
        },
        "modalities": sorted(modalities),
        "paper_ids": [paper.paper_id for paper in papers],
        "duration_s": round(time.time() - started, 1),
        **runner.stats.as_dict(settings),
    }
    paths = write_run_outputs(PROJECT_ROOT / "outputs/runs" / run_id, results, manifest)
    if cache is not None:
        cache.close()

    stats = runner.stats
    print(
        f"run {run_id}: papers={stats.papers} calls={stats.api_calls} cache_hits={stats.cache_hits} "
        f"tokens in/out={stats.prompt_tokens}/{stats.completion_tokens} "
        f"measurements kept={stats.measurements_kept} grounding={dict(stats.grounding)} "
        f"implausible={stats.implausible} invalid_items={stats.invalid_items}"
    )
    print(f"outputs: {paths['all'].parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
