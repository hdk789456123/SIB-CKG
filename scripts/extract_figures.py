"""Describe figures of MinerU papers with a vision model (plan v2, R2b).

    python scripts/extract_figures.py --paper P005 --dry-run     # count figures, no API calls
    python scripts/extract_figures.py --paper P005 --max-figures 20
    python scripts/extract_figures.py --label-sheet --paper P005  # CSV for the 100-figure type check

Model: VISION_PRIMARY_MODEL / VLM_BASE_URL (fallback OPENAI_*) from .env, e.g. a Qwen-VL model.
Outputs: outputs/figures/<run_id>/figures.jsonl (+ figure_text.jsonl for indexing).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.client import (
    OpenAICompatibleBackend,  # noqa: E402
)
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.figures import (  # noqa: E402
    FigureDescriber,
    parse_figure_refs,
)


def collect(paper_ids: list[str], limit: int) -> list:
    refs = []
    for paper_id in paper_ids:
        for md in sorted((PROJECT_ROOT / "data/processed/mineru").glob(f"{paper_id}_*/full.md")):
            refs += parse_figure_refs(paper_id, md.read_text(encoding="utf-8", errors="replace"), md.parent)
    return refs[:limit] if limit else refs


def vision_settings() -> ExtractionSettings:
    base = ExtractionSettings(_env_file=str(PROJECT_ROOT / ".env"))  # type: ignore[call-arg]
    import os

    env = {}
    for line in (PROJECT_ROOT / ".env").read_text(encoding="utf-8").splitlines() if (PROJECT_ROOT / ".env").exists() else []:
        key, _, value = line.partition("=")
        env[key.strip()] = value.strip().strip("'\"")
    env.update({k: v for k, v in os.environ.items() if k.startswith(("VISION_", "VLM_"))})
    return base.model_copy(update={
        "model": env.get("VISION_PRIMARY_MODEL") or base.model,
        "base_url": env.get("VLM_BASE_URL") or base.base_url,
        "disable_thinking": True,
        "max_output_tokens": 1500,
    })


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--paper", action="append", default=[])
    parser.add_argument("--max-figures", type=int, default=0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--label-sheet", action="store_true", help="write a CSV to hand-label figure types")
    parser.add_argument("--run-name", default="figures")
    args = parser.parse_args(argv)

    refs = collect(args.paper, args.max_figures)
    if not refs:
        print("no figures found (check --paper ids and MinerU output)")
        return 1
    if args.label_sheet:
        out = PROJECT_ROOT / "data/gold/figure_types.csv"
        if out.exists():
            print(f"{out} exists; refusing to overwrite your labels")
            return 1
        with out.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["image_sha256", "paper_id", "figure_id", "image_path", "caption", "human_type"])
            for ref in refs:
                writer.writerow([ref.sha256, ref.paper_id, ref.figure_id, ref.image_path, ref.caption[:200], ""])
        print(f"wrote {len(refs)} rows -> {out}")
        return 0
    if args.dry_run:
        print(f"{len(refs)} figures in {len({r.paper_id for r in refs})} papers; ~{len(refs)} VLM calls")
        return 0

    settings = vision_settings()
    cache = ResponseCache(PROJECT_ROOT / settings.cache_path)
    describer = FigureDescriber(OpenAICompatibleBackend(settings), model=settings.model, cache=cache)

    async def run() -> list:
        gate = asyncio.Semaphore(max(1, settings.concurrency))

        async def one(ref):  # type: ignore[no-untyped-def]
            async with gate:
                return await describer.describe(ref)

        return [r for r in await asyncio.gather(*(one(ref) for ref in refs)) if r]

    records = asyncio.run(run())
    cache.close()
    out_dir = PROJECT_ROOT / "outputs/figures" / f"{time.strftime('%Y%m%d-%H%M%S')}_{args.run_name}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "figures.jsonl").write_text("".join(r.model_dump_json() + "\n" for r in records), encoding="utf-8")
    (out_dir / "figure_text.jsonl").write_text(
        "".join(json.dumps({"paper_id": r.paper_id, "figure_id": r.figure_id, "text": r.to_text()}, ensure_ascii=False) + "\n" for r in records),
        encoding="utf-8",
    )
    print(f"{len(records)}/{len(refs)} described; stats={dict(describer.stats)} -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
