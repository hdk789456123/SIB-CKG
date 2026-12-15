"""Repeat-run stability of extraction on fixed papers (plan v2, R2).

Re-extracts the same chunks several times with caching disabled and reports the pairwise
Jaccard agreement of the resulting record sets. This separates sampling noise from genuine
extraction failure and answers the reviewer question "would your numbers change on a re-run?".

Costs N x the normal API calls for the selected papers, so run it on a handful of papers.

Usage:
    python scripts/check_extraction_stability.py --paper P005 --runs 3
    python scripts/check_extraction_stability.py --paper P005 --paper P054 --runs 5 --out outputs/stability.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.llm_extraction.client import (  # noqa: E402
    ExtractionClient,
    OpenAICompatibleBackend,
)
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.runner import (  # noqa: E402
    ExtractionRunner,
    PaperInput,
)
from backend.infrastructure.ingestion.llm_extraction.stability import (
    stability_from_runs,  # noqa: E402
)

MINERU_DIR = PROJECT_ROOT / "data/processed/mineru"


def load_paper(paper_id: str) -> PaperInput | None:
    matches = sorted(MINERU_DIR.glob(f"{paper_id}_*/full.md"))
    if not matches:
        return None
    return PaperInput(paper_id, matches[0].read_text(encoding="utf-8", errors="replace"), "")


async def measure(paper: PaperInput, runs: int, settings: ExtractionSettings, modalities: frozenset[str]) -> dict:
    client = ExtractionClient(OpenAICompatibleBackend(settings), max_retries=settings.max_retries)
    results = []
    for _ in range(runs):
        # No cache: a cache hit would return identical output and fake perfect stability.
        runner = ExtractionRunner(client, settings, cache=None, modalities=modalities)
        results.append(await runner.extract_paper(paper))
    report = stability_from_runs([result.measurements for result in results])
    return {"paper_id": paper.paper_id, **asdict(report)}


async def main_async(args: argparse.Namespace) -> int:
    settings = ExtractionSettings()
    modalities = frozenset(item.strip() for item in args.modalities.split(",") if item.strip())
    reports = []
    for paper_id in args.paper:
        paper = load_paper(paper_id)
        if paper is None:
            print(f"skip {paper_id}: no data/processed/mineru/{paper_id}_*/full.md")
            continue
        reports.append(await measure(paper, max(2, args.runs), settings, modalities))
        print(json.dumps(reports[-1], ensure_ascii=False))

    if not reports:
        print("nothing measured; parse the papers first (scripts/queue_mineru.py --run)")
        return 1
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    mean = sum(report["mean_jaccard"] for report in reports) / len(reports)
    print(f"papers: {len(reports)} | mean Jaccard across runs: {mean:.3f} -> {out_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--paper", action="append", required=True, help="paper id, repeatable (e.g. P005)")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--modalities", default="text,table,caption")
    parser.add_argument("--out", default="outputs/stability/extraction_stability.json")
    return asyncio.run(main_async(parser.parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())
