"""Summarise extraction errors for the thesis error analysis (plan v2, R2 step 3).

Reads the ``errors.csv`` written by ``eval_extraction.py`` (one row per strict-mode error,
already labelled ``wrong_material`` / ``value_off`` / ``wrong_property`` / ``missed`` /
``spurious``) and produces

* a per-category count table (``error_categories.csv``), and
* a stratified sample of ``--sample`` rows (``error_samples.csv``) spread over categories
  and papers, so a manual read does not over-represent one bad paper.

Usage:
    python scripts/summarize_errors.py --errors outputs/eval/r2/C/errors.csv --out outputs/eval/r2
"""

from __future__ import annotations

import argparse
import csv
import random
from collections import Counter, defaultdict
from pathlib import Path

SAMPLE_FIELDS = [
    "category", "kind", "paper_id", "property", "value", "material_mention",
    "c_rate", "cycle_number", "evidence_quote",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--errors", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--sample", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    rows = list(csv.DictReader(Path(args.errors).open(encoding="utf-8-sig", newline="")))
    if not rows:
        print("errors.csv 为空：没有错误可分析")
        return 1

    counts = Counter(row["category"] for row in rows)
    by_paper: dict[str, Counter] = defaultdict(Counter)
    for row in rows:
        by_paper[row["paper_id"]][row["category"]] += 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    with (out_dir / "error_categories.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["category", "count", "share"])
        total = len(rows)
        for category, count in counts.most_common():
            writer.writerow([category, count, round(count / total, 4)])

    # Round-robin over categories, then over papers inside a category: a paper with 20
    # spurious rows should not dominate the 100-case read.
    rng = random.Random(args.seed)
    buckets: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        buckets[row["category"]].append(row)
    for category in buckets:
        grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in buckets[category]:
            grouped[row["paper_id"]].append(row)
        for paper_rows in grouped.values():
            rng.shuffle(paper_rows)
        ordered: list[dict[str, str]] = []
        while any(grouped.values()):
            for paper_id in sorted(grouped):
                if grouped[paper_id]:
                    ordered.append(grouped[paper_id].pop())
        buckets[category] = ordered

    sample: list[dict[str, str]] = []
    while len(sample) < args.sample and any(buckets.values()):
        for category in sorted(buckets):
            if buckets[category] and len(sample) < args.sample:
                sample.append(buckets[category].pop(0))

    with (out_dir / "error_samples.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SAMPLE_FIELDS)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in SAMPLE_FIELDS} for row in sample])

    print(f"错误 {len(rows)} 条，抽样 {len(sample)} 条 -> {out_dir}")
    for category, count in counts.most_common():
        print(f"  {category:16s} {count:4d}  {count / len(rows):.1%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
