"""Export the regex baseline on a gold split's MinerU markdown (plan v2, R0/R2 group A).

``export_regex_baseline.py`` reads the legacy ``extraction_preview.jsonl``, which only ever
covered the old P001-P100 corpus and is no longer on disk. Group A of the R2 ablation needs
predictions on the *current* gold split, so this script runs the same legacy extractor
(``extract_metadata``) directly over each gold paper's ``full.md`` and converts the result
through ``regex_baseline_records`` — the exact same conversion the old export used, so the
baseline stays comparable.

The legacy extractor is chunk-level and has no material identity or per-condition binding:
it reports one capacity and one retention per chunk, with the chunk's own C-rate / cycles /
voltage window attached as a best guess. That limitation is the point of the baseline.

Usage:
    python scripts/export_regex_baseline_gold.py --split test
    python scripts/export_regex_baseline_gold.py --split test \
        --out outputs/eval/regex_baseline/test/predictions.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.extraction_io import (  # noqa: E402
    regex_baseline_records,
    write_measurements_jsonl,
)
from backend.infrastructure.retrieval.metadata_extraction import extract_metadata  # noqa: E402

PAPERS = PROJECT_ROOT / "data/gold/papers.csv"


def _chunks(markdown: str, max_chars: int = 1200) -> list[str]:
    """Split on blank lines, then merge into blocks of roughly ``max_chars``.

    The legacy extractor takes a unit of text and reports at most one value per property in
    it, so the block size sets how many predictions it can make per paper. Paragraph grouping
    is the closest match to the chunks the original preview was built from.
    """
    paragraphs = [part.strip() for part in markdown.split("\n\n") if part.strip()]
    blocks: list[str] = []
    buffer = ""
    for paragraph in paragraphs:
        if buffer and len(buffer) + len(paragraph) > max_chars:
            blocks.append(buffer)
            buffer = paragraph
        else:
            buffer = f"{buffer}\n\n{paragraph}" if buffer else paragraph
    if buffer:
        blocks.append(buffer)
    return blocks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", default="test", choices=["dev", "test", "all"])
    parser.add_argument(
        "--out",
        default="",
        help="output jsonl (default outputs/eval/regex_baseline/<split>/predictions.jsonl)",
    )
    parser.add_argument("--max-chars", type=int, default=1200)
    args = parser.parse_args(argv)

    papers = [
        row
        for row in csv.DictReader(PAPERS.open(encoding="utf-8-sig"))
        if args.split == "all" or row["split"] == args.split
    ]
    out = Path(args.out) if args.out else (
        PROJECT_ROOT / f"outputs/eval/regex_baseline/{args.split}/predictions.jsonl"
    )

    rows: list[dict[str, object]] = []
    missing: list[str] = []
    for paper in papers:
        md_path = PROJECT_ROOT / paper["md_path"]
        if not md_path.exists():
            missing.append(paper["paper_id"])
            continue
        markdown = md_path.read_text(encoding="utf-8", errors="ignore")
        for index, block in enumerate(_chunks(markdown, args.max_chars)):
            extracted = extract_metadata(block)
            if not any(
                extracted.get(key) is not None
                for key in ("max_capacity_mAh_g", "best_retention_pct", "max_cycle_count")
            ):
                continue
            # ``regex_baseline_records`` derives the paper id from ``source`` with
            # ``(?:^|[/_\\])(P\d{3,4})_``, so the id must be followed by an underscore.
            rows.append({
                "source": f"{paper['paper_id']}_{md_path.name}#chunk{index}",
                "modality": "text",
                "evidence_text": block[:500],
                **extracted,
            })

    records = regex_baseline_records(rows)
    count = write_measurements_jsonl(records, out)
    by_property = Counter(record.property for record in records)
    by_paper = Counter(record.paper_id for record in records)
    print(f"{len(papers)} papers ({args.split}), {len(rows)} chunks with values")
    print(f"wrote {count} regex records ({dict(by_property)}) covering {len(by_paper)} papers -> {out}")
    if missing:
        print(f"  missing full.md for {len(missing)} papers: {missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
