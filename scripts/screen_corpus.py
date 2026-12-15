"""Screen registry entries (rules + LLM) and manage the human spot-check (plan v2, R1).

Usage:
    python scripts/screen_corpus.py --rules-only          # free: rule stage only
    python scripts/screen_corpus.py                       # rules + LLM for unscreened entries
    python scripts/screen_corpus.py --spotcheck 50        # export a random sample for manual check
    python scripts/screen_corpus.py --score-spotcheck     # accuracy of LLM labels vs your labels

The spot-check CSV (data/processed/screening_spotcheck.csv) has an empty ``human_label``
column: fill it with one of cathode_research / cathode_computational / review / off_topic,
then run --score-spotcheck. That accuracy goes into thesis chapter 3 (screening quality).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import random
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.corpus.registry import (  # noqa: E402
    load_registry,
    save_registry,
    write_summary,
)
from backend.infrastructure.ingestion.corpus.screening import screen_entries  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.cache import ResponseCache  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.client import (  # noqa: E402
    OpenAICompatibleBackend,
)
from backend.infrastructure.ingestion.llm_extraction.config import ExtractionSettings  # noqa: E402

REGISTRY = PROJECT_ROOT / "data/processed/corpus_registry.jsonl"
SPOTCHECK = PROJECT_ROOT / "data/processed/screening_spotcheck.csv"


def export_spotcheck(size: int, seed: int) -> int:
    entries = [e for e in load_registry(REGISTRY).values() if e.is_primary and e.screen_label]
    if SPOTCHECK.exists():
        print(f"{SPOTCHECK} exists; refusing to overwrite your manual labels")
        return 1
    rng = random.Random(seed)
    # Stratify by predicted label so rare labels are checked too.
    by_label: dict[str, list] = {}
    for entry in entries:
        by_label.setdefault(entry.screen_label, []).append(entry)
    sample = []
    for _label, group in sorted(by_label.items()):
        quota = max(3, round(size * len(group) / len(entries)))
        sample += rng.sample(sorted(group, key=lambda e: e.paper_id), min(quota, len(group)))
    with SPOTCHECK.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["paper_id", "title", "predicted_label", "predicted_family", "source", "reason", "human_label", "notes"])
        for entry in sorted(sample, key=lambda e: e.paper_id):
            writer.writerow([entry.paper_id, entry.title, entry.screen_label, entry.screen_family,
                             entry.screen_source, entry.screen_reason, "", ""])
    print(f"wrote {len(sample)} rows -> {SPOTCHECK}; fill the human_label column")
    return 0


def score_spotcheck() -> int:
    with SPOTCHECK.open(encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["human_label"].strip()]
    if not rows:
        print("no human labels yet")
        return 1
    correct = sum(row["human_label"].strip() == row["predicted_label"] for row in rows)
    include = {"cathode_research"}
    tp = sum(row["predicted_label"] in include and row["human_label"] in include for row in rows)
    fp = sum(row["predicted_label"] in include and row["human_label"] not in include for row in rows)
    fn = sum(row["predicted_label"] not in include and row["human_label"] in include for row in rows)
    print(f"label accuracy: {correct}/{len(rows)} = {correct / len(rows):.3f}")
    print(f"include-decision (cathode_research): precision={tp / max(tp + fp, 1):.3f} recall={tp / max(tp + fn, 1):.3f}")
    confusion = Counter((row["predicted_label"], row["human_label"].strip()) for row in rows)
    for (predicted, human), count in sorted(confusion.items()):
        print(f"  predicted={predicted:22s} human={human:22s} {count}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rules-only", action="store_true")
    parser.add_argument("--rescreen", action="store_true", help="also re-screen already labeled entries")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--model", default=None)
    parser.add_argument("--spotcheck", type=int, default=0)
    parser.add_argument("--score-spotcheck", action="store_true")
    parser.add_argument("--seed", type=int, default=20261107)
    args = parser.parse_args(argv)

    if args.spotcheck:
        return export_spotcheck(args.spotcheck, args.seed)
    if args.score_spotcheck:
        return score_spotcheck()

    entries = load_registry(REGISTRY)
    todo = [e for e in entries.values() if e.is_primary and (args.rescreen or not e.screen_label)]
    todo.sort(key=lambda e: e.paper_id)
    if args.limit:
        todo = todo[: args.limit]
    if args.rescreen:
        for entry in todo:
            entry.screen_label = entry.screen_family = entry.screen_reason = entry.screen_source = ""
            entry.screen_confidence = None
    settings = ExtractionSettings(_env_file=str(PROJECT_ROOT / ".env"))  # type: ignore[call-arg]
    if args.model:
        settings = settings.model_copy(update={"model": args.model})
    backend = None if args.rules_only else OpenAICompatibleBackend(settings)
    cache = ResponseCache(PROJECT_ROOT / settings.cache_path)
    print(f"screening {len(todo)} entries ({'rules only' if args.rules_only else 'rules + ' + settings.model})")
    stats = asyncio.run(
        screen_entries(todo, backend, model=settings.model, cache=cache,
                       concurrency=settings.concurrency, use_llm=not args.rules_only)
    )
    cache.close()
    save_registry(entries, REGISTRY)
    summary = write_summary(entries, REGISTRY.with_name("corpus_summary.json"))
    print(f"rules: review={stats.rule_review} off_topic={stats.rule_off_topic}; llm calls={stats.llm_calls} "
          f"cache_hits={stats.cache_hits} failed={stats.failed} tokens in/out={stats.prompt_tokens}/{stats.completion_tokens}")
    if stats.errors:
        print("errors (first 10):", stats.errors[:10])
    print("labels:", summary["screen_label"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
