"""Select the stratified gold-standard paper set for extraction evaluation (plan v2, R0).

Selection is reproducible (fixed seed) and documented per paper in ``data/gold/papers.csv``:

* only research articles with enough performance statements are eligible
  (reviews and data-poor papers would waste annotation effort);
* stratified by cathode family (default 12 layered oxide / 10 polyanion / 8 PBA);
* a small ``dev`` split (default 2 / 2 / 1) is the ONLY data prompts may be tuned on;
  everything else is ``test`` (plan v2, ADR-10).

Usage:
    python scripts/select_gold_papers.py
    python scripts/select_gold_papers.py --quota layered_oxide=12 --quota polyanion=10 --quota pba=8
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.text_normalization import (  # noqa: E402
    normalize_scientific_text,
)

FAMILY_ALIASES = {
    "layered oxide": "layered_oxide",
    "polyanion": "polyanion",
    "prussian blue analog": "pba",
}
DEFAULT_QUOTA = {"layered_oxide": 12, "polyanion": 10, "pba": 8}
DEFAULT_DEV = {"layered_oxide": 2, "polyanion": 2, "pba": 1}

_CAPACITY = re.compile(r"\d+(?:\.\d+)?\s*mAh/g")
_RETENTION = re.compile(r"\d+(?:\.\d+)?\s*%[^.]{0,80}?\d+\s*cycles", re.IGNORECASE)
_REVIEW = re.compile(
    r"\b(?:in this|this|the present)\s+(?:mini-?|critical\s+|comprehensive\s+)?review\b"
    r"|\bmeant to review\b|\b(?:insightful|comprehensive|systematic)\s+(?:review|overview)\b"
    r"|\bherein,?\s+we\s+(?:summarize|review)\b",
    re.IGNORECASE,
)
_REVIEW_WINDOW = 20000  # review statements often sit after the abstract / first section
_REFERENCES = re.compile(r"^#+\s*(?:references|acknowledg)", re.IGNORECASE | re.MULTILINE)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--literature", default=str(PROJECT_ROOT / "outputs/paper/tables/literature_master.csv")
    )
    parser.add_argument("--mineru-dir", default=str(PROJECT_ROOT / "data/processed/mineru"))
    parser.add_argument("--out", default=str(PROJECT_ROOT / "data/gold/papers.csv"))
    parser.add_argument("--seed", type=int, default=20261107)
    parser.add_argument(
        "--dev-strategy",
        choices=("random", "uncertainty"),
        default="random",
        help="how to pick the dev split: random (unbiased) or uncertainty (lowest extraction confidence, prompt tuning only)",
    )
    parser.add_argument(
        "--uncertainty-file",
        default="",
        help="JSONL with paper_id and confidence/similarity, used by --dev-strategy uncertainty",
    )
    parser.add_argument("--min-signal", type=int, default=5)
    parser.add_argument("--quota", action="append", default=[], help="family=count, repeatable")
    parser.add_argument("--dev", action="append", default=[], help="family=count, repeatable")
    parser.add_argument("--force", action="store_true", help="overwrite an existing papers.csv")
    return parser.parse_args(argv)


def _parse_counts(items: list[str], default: dict[str, int]) -> dict[str, int]:
    counts = dict(default)
    for item in items:
        name, _, value = item.partition("=")
        counts[name.strip()] = int(value)
    return counts


def find_full_md(mineru_dir: Path, paper_id: str) -> Path | None:
    matches = sorted(mineru_dir.glob(f"{paper_id}_*/full.md"))
    return matches[0] if matches else None


def body_text(markdown: str) -> str:
    """Drop the reference list / acknowledgements tail before measuring signal."""
    match = _REFERENCES.search(markdown)
    return markdown[: match.start()] if match else markdown


def performance_signal(text: str) -> int:
    return len(_CAPACITY.findall(text)) + len(_RETENTION.findall(text))


def choose_dev(
    chosen: list[dict[str, object]],
    count: int,
    rng: random.Random,
    *,
    strategy: str = "random",
    uncertainty: dict[str, float] | None = None,
) -> set[str]:
    """Pick the dev papers.

    ``random`` keeps the dev split unbiased. ``uncertainty`` is for prompt tuning only: the
    papers the extractor is least sure about carry the most information per annotation, but
    using it for the **test** split would bias F1 downwards, so test must stay random.
    """
    if count <= 0 or not chosen:
        return set()
    if strategy == "uncertainty":
        scores = uncertainty or {}
        ranked = sorted(
            chosen,
            key=lambda item: (float(scores.get(str(item["paper_id"]), 1.0)), str(item["paper_id"])),
        )
        picked = ranked[:count]
    else:
        picked = rng.sample(chosen, min(count, len(chosen)))
    return {str(item["paper_id"]) for item in picked}


def load_uncertainty(path: Path) -> dict[str, float]:
    """Read paper_id -> confidence from a JSONL file; unknown papers stay at the default."""
    scores: dict[str, float] = {}
    if not path.exists():
        return scores
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        paper_id = str(row.get("paper_id", ""))
        value = row.get("confidence", row.get("grounding_similarity"))
        if paper_id and value is not None:
            scores[paper_id] = float(value)
    return scores


def looks_like_review(title: str, text: str) -> bool:
    if re.search(r"\b(review|perspective|roadmap|progress in|recent advances)\b", title, re.IGNORECASE):
        return True
    return bool(_REVIEW.search(text[:_REVIEW_WINDOW]))


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_path = Path(args.out)
    if out_path.exists() and not args.force:
        print(f"{out_path} already exists; refusing to overwrite annotated selection (use --force).")
        return 1

    quota = _parse_counts(args.quota, DEFAULT_QUOTA)
    dev = _parse_counts(args.dev, DEFAULT_DEV)
    mineru_dir = Path(args.mineru_dir)

    with open(args.literature, encoding="utf-8-sig", newline="") as handle:
        literature = list(csv.DictReader(handle))

    pools: dict[str, list[dict[str, object]]] = {name: [] for name in quota}
    skipped: dict[str, int] = {"no_markdown": 0, "review": 0, "low_signal": 0, "other_family": 0}
    for row in literature:
        family = FAMILY_ALIASES.get(str(row.get("cathode_family", "")).strip())
        if family not in pools:
            skipped["other_family"] += 1
            continue
        md_path = find_full_md(mineru_dir, row["paper_id"])
        if md_path is None:
            skipped["no_markdown"] += 1
            continue
        raw = md_path.read_text(encoding="utf-8", errors="replace")
        text = normalize_scientific_text(body_text(raw))
        if looks_like_review(row.get("title", ""), text):
            skipped["review"] += 1
            continue
        signal = performance_signal(text)
        if signal < args.min_signal:
            skipped["low_signal"] += 1
            continue
        pools[family].append(
            {
                "paper_id": row["paper_id"],
                "title": row.get("title", ""),
                "family": family,
                "perf_signal": signal,
                "n_tables": raw.count("<table"),
                "md_path": str(md_path.relative_to(PROJECT_ROOT)),
            }
        )

    rng = random.Random(args.seed)
    uncertainty = load_uncertainty(Path(args.uncertainty_file).expanduser()) if args.uncertainty_file else {}
    selected: list[dict[str, object]] = []
    for family, count in quota.items():
        pool = sorted(pools[family], key=lambda item: str(item["paper_id"]))
        if len(pool) < count:
            print(f"warning: {family} has only {len(pool)} eligible papers (quota {count})")
        chosen = rng.sample(pool, min(count, len(pool)))
        chosen.sort(key=lambda item: str(item["paper_id"]))
        dev_ids = choose_dev(chosen, dev.get(family, 0), rng, strategy=args.dev_strategy, uncertainty=uncertainty)
        for item in chosen:
            split = "dev" if item["paper_id"] in dev_ids else "test"
            selected.append(
                {
                    **item,
                    "split": split,
                    "selection_reason": (
                        f"stratified random (seed={args.seed}) from {len(pool)} eligible "
                        f"{family} research articles with perf_signal>={args.min_signal}"
                    ),
                }
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["paper_id", "title", "family", "split", "perf_signal", "n_tables", "md_path", "selection_reason"]
    with out_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(selected)

    print(f"eligible per family: { {name: len(pool) for name, pool in pools.items()} }")
    print(f"skipped: {skipped}")
    print(
        f"selected {len(selected)} papers "
        f"(dev={sum(1 for s in selected if s['split'] == 'dev')}, "
        f"test={sum(1 for s in selected if s['split'] == 'test')}) -> {out_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
