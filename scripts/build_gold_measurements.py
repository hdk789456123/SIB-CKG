"""Merge the per-paper gold drafts into ``data/gold/measurements.csv`` (plan v2, R0).

The evaluation code (``backend/infrastructure/eval/extraction_io.py``) reads
``data/gold/measurements.csv``, but annotation happens one paper at a time in
``data/gold/drafts/P*_draft.csv``. This script concatenates those drafts in the order of
``data/gold/papers.csv`` after re-running the same per-row checks as
``scripts/validate_gold_drafts.py`` (imported, not copied), and refuses to write anything
if a row is malformed.

Usage:
    python scripts/build_gold_measurements.py
    python scripts/build_gold_measurements.py --allow-row-count-change
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.validate_gold_drafts import check_row  # noqa: E402

GOLD_DIR = PROJECT_ROOT / "data/gold"
DRAFT_DIR = GOLD_DIR / "drafts"
SHEET_DIR = GOLD_DIR / "sheets_v2"
OUTPUT = GOLD_DIR / "measurements.csv"

HEADER = [
    "paper_id", "material_mention", "formula", "property", "value", "unit", "value_raw",
    "current_density_mA_g", "c_rate", "voltage_low_V", "voltage_high_V", "cycle_number",
    "temperature_C", "modality", "evidence_quote", "annotator", "notes",
]
# Row count at the end of the 30-paper annotation pass; a different number is suspicious
# enough to stop and look, but the drafts stay the source of truth when it legitimately changes.
EXPECTED_ROWS = 569
EXPECTED_PAPERS = 30


def paper_order() -> list[str]:
    with (GOLD_DIR / "papers.csv").open(encoding="utf-8-sig", newline="") as handle:
        return [str(row["paper_id"]) for row in csv.DictReader(handle)]


def read_draft(paper_id: str) -> list[dict[str, str]]:
    path = DRAFT_DIR / f"{paper_id}_draft.csv"
    if not path.exists():
        raise SystemExit(f"缺少草稿：{path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--allow-row-count-change",
        action="store_true",
        help="skip the 569-row expectation check (after a deliberate re-annotation)",
    )
    args = parser.parse_args(argv[1:])

    order = paper_order()
    if len(order) != EXPECTED_PAPERS and not args.allow_row_count_change:
        raise SystemExit(f"papers.csv 有 {len(order)} 篇，预期 {EXPECTED_PAPERS} 篇")

    rows: list[list[str]] = []
    problems: list[str] = []
    for paper_id in order:
        sheet = (SHEET_DIR / f"{paper_id}.md").read_text(encoding="utf-8")
        for index, row in enumerate(read_draft(paper_id), start=2):
            if row.get("paper_id") != paper_id:
                problems.append(f"{paper_id}_draft.csv:{index} paper_id 不符：{row.get('paper_id')}")
                continue
            for problem in check_row(row, sheet):
                problems.append(f"{paper_id}_draft.csv:{index} {problem}")
            rows.append([row.get(column, "") for column in HEADER])

    # Same value for two samples or two conditions is legitimate (§6.2 / §6.3), so the
    # duplicate key must carry the sample and every condition field. Dropping the mention
    # here folded NLCR-Ar/NLCR-Air and C-FeHCF/H-FeHCF into false duplicates.
    keys = Counter(
        (row[0], row[1], row[3], row[4], row[7], row[8], row[11], row[12], row[9], row[10])
        for row in rows
    )
    for key, count in keys.items():
        if count > 1:
            problems.append(f"重复行 {key} 出现 {count} 次")

    if problems:
        print(f"{len(problems)} 个问题，未写入：", file=sys.stderr)
        for problem in problems[:20]:
            print("   ", problem, file=sys.stderr)
        return 1

    if len(rows) != EXPECTED_ROWS and not args.allow_row_count_change:
        print(
            f"行数 {len(rows)} != 预期 {EXPECTED_ROWS}；确认后加 --allow-row-count-change",
            file=sys.stderr,
        )
        return 1

    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        writer.writerows(rows)

    by_split = Counter()
    split_of = {}
    with (GOLD_DIR / "papers.csv").open(encoding="utf-8-sig", newline="") as handle:
        for record in csv.DictReader(handle):
            split_of[str(record["paper_id"])] = str(record.get("split", ""))
    for row in rows:
        by_split[split_of.get(row[0], "")] += 1
    print(f"写入 {OUTPUT.relative_to(PROJECT_ROOT)}：{len(rows)} 行 / {len(order)} 篇")
    print("   ", dict(sorted(by_split.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
