"""Verify every gold draft row's evidence quote against the parsed paper (plan v2, R0).

Each draft row carries ``evidence_quote`` copied from the MinerU output. This script
locates that quote in the paper's ``content_list.json`` blocks and reports:

* ``not_found``        — the quote appears in no block (transcription drift or wrong paper)
* ``modality_mismatch`` — the row says ``caption`` / ``table`` but the quote only occurs
                          in a body-text block (fixable with ``--fix-modality``)

Table rows are matched loosely: MinerU stores tables as HTML, while the draft quotes were
re-flowed with ``|`` separators, so the check falls back to "value and sample both occur
in one table block". Figure-caption rows are checked against caption fields as well.

Usage:
    python scripts/check_gold_quotes.py                  # report + data/gold/quote_check.csv
    python scripts/check_gold_quotes.py --fix-modality   # rewrite drafts where unambiguous
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.text_normalization import (  # noqa: E402
    normalize_scientific_text,
)

GOLD_DIR = PROJECT_ROOT / "data/gold"
DRAFT_DIR = GOLD_DIR / "drafts"
QUOTE_PREFIX = 45


def compact(text: object) -> str:
    return re.sub(r"\s+", "", normalize_scientific_text(str(text or "")))


def strings_of(node: object) -> list[str]:
    """Every string inside a content_list block (text, table HTML, captions, footnotes)."""
    if isinstance(node, str):
        return [node]
    if isinstance(node, list):
        out: list[str] = []
        for item in node:
            out.extend(strings_of(item))
        return out
    if isinstance(node, dict):
        out = []
        for value in node.values():
            out.extend(strings_of(value))
        return out
    return []


def load_blocks(md_path: str) -> list[tuple[str, str]]:
    """(block type, normalized text) for one paper; empty list if MinerU output is missing."""
    directory = Path(md_path).parent
    candidates = sorted(directory.glob("*_content_list.json"))
    if not candidates:
        return []
    blocks = json.loads(candidates[0].read_text(encoding="utf-8"))
    return [
        (str(block.get("type") or ""), compact(" ".join(strings_of(block))))
        for block in blocks
        if isinstance(block, dict)
    ]


def locate(row: dict[str, str], blocks: list[tuple[str, str]]) -> tuple[list[str], bool]:
    """Return (block types containing the quote, table-value fallback used)."""
    prefix = compact(row.get("evidence_quote", ""))[:QUOTE_PREFIX]
    if not prefix:
        return [], False
    found = [kind for kind, text in blocks if prefix in text]
    if found:
        return found, False
    if row.get("modality") == "table":
        value = compact(row.get("value", ""))
        mention = compact(row.get("material_mention", ""))[:12]
        if value:
            for kind, text in blocks:
                if kind == "table" and value in text and (not mention or mention in text):
                    return ["table"], True
    return [], False


def fix_modality(path: Path, changes: dict[int, str]) -> None:
    if not changes:
        return
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        rows = list(reader)
    for index, row in enumerate(rows, start=2):
        if index in changes:
            row["modality"] = changes[index]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gold-dir", default=str(GOLD_DIR))
    parser.add_argument("--fix-modality", action="store_true")
    args = parser.parse_args(argv)

    gold_dir = Path(args.gold_dir)
    papers = {
        row["paper_id"]: row["md_path"]
        for row in csv.DictReader((gold_dir / "papers.csv").open(encoding="utf-8-sig"))
    }

    issues: list[dict[str, object]] = []
    per_draft_changes: dict[Path, dict[int, str]] = {}
    total = 0
    for draft in sorted((gold_dir / "drafts").glob("*_draft.csv")):
        paper_id = draft.name.removesuffix("_draft.csv")
        blocks = load_blocks(papers.get(paper_id, ""))
        if not blocks:
            issues.append({"paper_id": paper_id, "row": 0, "issue": "no_parsed_source",
                           "modality": "", "found": "", "value": ""})
            continue
        with draft.open(encoding="utf-8-sig", newline="") as handle:
            for index, row in enumerate(csv.DictReader(handle), start=2):
                total += 1
                found, table_fallback = locate(row, blocks)
                if not found:
                    issues.append({"paper_id": paper_id, "row": index, "issue": "not_found",
                                   "modality": row.get("modality", ""), "found": "",
                                   "value": row.get("value", "")})
                    continue
                claimed = row.get("modality", "")
                body_only = set(found) == {"text"}
                if claimed in {"caption", "table"} and body_only and not table_fallback:
                    issues.append({"paper_id": paper_id, "row": index,
                                   "issue": "modality_mismatch", "modality": claimed,
                                   "found": "/".join(found), "value": row.get("value", "")})
                    per_draft_changes.setdefault(draft, {})[index] = "text"

    out = gold_dir / "quote_check.csv"
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["paper_id", "row", "issue", "modality", "found", "value"])
        writer.writeheader()
        writer.writerows(issues)

    if args.fix_modality:
        for draft, changes in per_draft_changes.items():
            fix_modality(draft, changes)

    not_found = [row for row in issues if row["issue"] == "not_found"]
    mismatched = [row for row in issues if row["issue"] == "modality_mismatch"]
    print(f"检查 {total} 行：not_found {len(not_found)}，modality 不符 {len(mismatched)} -> {out.relative_to(PROJECT_ROOT)}")
    for row in not_found[:10]:
        print(f"  ! {row['paper_id']} 第 {row['row']} 行未找到引文")
    if args.fix_modality and mismatched:
        print(f"已把 {len(mismatched)} 行的 modality 改为 text，请重建 measurements.csv")
    return 1 if not_found else 0


if __name__ == "__main__":
    raise SystemExit(main())
