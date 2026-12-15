"""List the gold rows most likely to need a human PDF check before freezing (plan v2, R0).

Checking all 569 rows against the PDFs is slow; most rows are plain "value stated in the
body text" and the annotation guideline makes them unambiguous. The rows that went through
a judgement call are flagged here so the review starts with them:

* ``caption``      — the number is only in a figure caption (MinerU caption text is noisier)
* ``inherited``    — the voltage window / temperature came from another paragraph (§2.1)
* ``respectively`` — the sample↔value pairing relies on sentence order (§6.8)
* ``approx``       — "~", "≈", "about" (§6.4), or a bound ">" / "<" (§6.5)
* ``conflict``     — the paper states a different value elsewhere (see conflicts.md)
* ``computed``     — the note mentions an inference (cycle count, from-to mapping)

Usage:
    python scripts/flag_gold_rows.py                 # writes data/gold/review_flagged.md
    python scripts/flag_gold_rows.py --paper P099    # one paper to stdout
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GOLD_DIR = PROJECT_ROOT / "data/gold"
DRAFT_DIR = GOLD_DIR / "drafts"
OUTPUT = GOLD_DIR / "review_flagged.md"

APPROX_PREFIX = re.compile(r"^(~|≈|about\b|ca\.?\s|approximately\b|around\b)", re.I)


def is_approx(row: dict[str, str]) -> bool:
    """Only the value itself must be approximate — ``25~°C`` is a condition, not a caveat."""
    raw = str(row.get("value_raw") or "").strip()
    if "approx" in row.get("notes", "").lower():
        return True
    if APPROX_PREFIX.match(raw):
        return True
    return bool(re.search(r"(?<![0-9])[<>]\s*\d", raw))


def conflict_values() -> dict[str, set[str]]:
    """Numeric tokens mentioned in each paper's conflicts.md section.

    Flagging every row of a paper that has *one* conflicting number buried 29 rows of
    P099 in the review list; only rows whose value is actually discussed need a look.
    """
    path = DRAFT_DIR / "conflicts.md"
    values: dict[str, set[str]] = {}
    current: str | None = None
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        heading = re.match(r"##\s+(P\d+)", line)
        if heading:
            current = heading.group(1)
            values.setdefault(current, set())
        elif current:
            values[current].update(re.findall(r"\d+(?:\.\d+)?", line))
    return values


CONFLICT_VALUES = conflict_values()

RULES = [
    ("conflict", lambda row: str(row.get("value", "")) in CONFLICT_VALUES.get(row.get("paper_id", ""), set())),
    ("computed", lambda row: any(token in row.get("notes", "").lower()
        for token in ("推断", "from-to", "order unverified", "接续"))),
    ("inherited", lambda row: "inherited" in row.get("notes", "").lower()),
    ("pairing", lambda row: "respectively 顺序" in row.get("notes", "")
        or "respectively" in row.get("notes", "").lower()),
    ("approx", is_approx),
    ("caption", lambda row: row.get("modality") == "caption"),
]


def rows_of(paper_id: str) -> list[dict[str, str]]:
    path = DRAFT_DIR / f"{paper_id}_draft.csv"
    return list(csv.DictReader(path.open(encoding="utf-8-sig", newline="")))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--paper", help="only this paper, printed to stdout")
    args = parser.parse_args(argv)

    papers = [args.paper] if args.paper else sorted(
        path.name.removesuffix("_draft.csv") for path in DRAFT_DIR.glob("*_draft.csv")
    )

    lines: list[str] = []
    total = flagged = 0
    for paper_id in papers:
        hits = []
        for index, row in enumerate(rows_of(paper_id), start=2):
            total += 1
            reasons = [name for name, rule in RULES if rule(row)]
            if reasons:
                flagged += 1
                hits.append((index, row, reasons))
        if not hits:
            continue
        lines.append(f"\n## {paper_id}（{len(hits)} 行待核）\n")
        lines.append("| 行 | 样品 | 属性 | 值 | 标记 | 原文片段 |")
        lines.append("|---|---|---|---|---|---|")
        for index, row, reasons in hits:
            quote = row.get("evidence_quote", "").replace("|", "\\|")[:80]
            lines.append(
                f"| {index} | {row.get('material_mention','')} | {row.get('property','')} "
                f"| {row.get('value','')} | {', '.join(reasons)} | {quote} |"
            )

    text = "\n".join(lines)
    if args.paper:
        print(text or "没有需要复核的行")
        return 0

    header = (
        "# 金标准高风险行复核清单\n\n"
        "> 由 `scripts/flag_gold_rows.py` 生成。标记含义见脚本 docstring；\n"
        "> 未被标记的行是“正文直接写明的数值”，按规范不需要逐条复核。\n"
        f"> 总计 {total} 行，其中 {flagged} 行带标记。\n"
    )
    OUTPUT.write_text(header + text + "\n", encoding="utf-8")
    print(f"写入 {OUTPUT.relative_to(PROJECT_ROOT)}：{flagged}/{total} 行带标记")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
