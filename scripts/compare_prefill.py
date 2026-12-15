"""AI-prefill vs gold draft comparison (supplementary, NOT human IAA).

The prefill files under ``data/gold/reannotation/prefill/`` were produced by a model from
``annotation_guideline.md`` and ``sheets_v2/<paper>.md`` only; they never read the drafts.
They are a *model* re-annotation, so this comparison is a supplementary reliability check
for the gold standard. It is not inter-annotator agreement and must never be reported as
such; the thesis label is "AI-prefill 对照（模型复标，非人工）".

Usage:
    python scripts/compare_prefill.py
    python scripts/compare_prefill.py --papers P0209,P0217 --out /tmp/prefill.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.extraction_io import load_measurements  # noqa: E402
from backend.infrastructure.eval.matching import match_records  # noqa: E402
from backend.infrastructure.eval.metrics import PRF, prf_from_match  # noqa: E402

FIELDS = [
    "paper_id", "n_draft", "n_prefill",
    "tp", "fp", "fn", "precision", "recall", "f1",
    "relaxed_tp", "relaxed_precision", "relaxed_recall", "relaxed_f1",
]


def score_pair(reference, second) -> dict[str, object]:
    strict = prf_from_match(match_records(reference, second, mode="strict"))
    relaxed = prf_from_match(match_records(reference, second, mode="relaxed"))
    return {
        "n_draft": len(reference),
        "n_prefill": len(second),
        "tp": strict.tp, "fp": strict.fp, "fn": strict.fn,
        "precision": round(strict.precision, 4), "recall": round(strict.recall, 4),
        "f1": round(strict.f1, 4),
        "relaxed_tp": relaxed.tp,
        "relaxed_precision": round(relaxed.precision, 4),
        "relaxed_recall": round(relaxed.recall, 4),
        "relaxed_f1": round(relaxed.f1, 4),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--drafts", default=str(PROJECT_ROOT / "data/gold/drafts"))
    parser.add_argument("--prefill", default=str(PROJECT_ROOT / "data/gold/reannotation/prefill"))
    parser.add_argument("--papers", help="comma-separated ids; default all prefill files")
    parser.add_argument("--out", default=str(PROJECT_ROOT / "outputs/eval/iaa/prefill_vs_draft.csv"))
    args = parser.parse_args(argv)

    drafts_dir = Path(args.drafts)
    prefill_dir = Path(args.prefill)
    if args.papers:
        paths = [prefill_dir / f"{part.strip()}_prefill.csv" for part in args.papers.split(",")]
    else:
        paths = sorted(prefill_dir.glob("*_prefill.csv"))

    rows: list[dict[str, object]] = []
    skipped: list[str] = []
    strict_total = [0, 0, 0]
    relaxed_total = [0, 0, 0]
    for path in paths:
        paper_id = path.name.removesuffix("_prefill.csv")
        reference_path = drafts_dir / f"{paper_id}_draft.csv"
        if not path.exists():
            skipped.append(f"{paper_id}（没有预填文件）")
            continue
        if not reference_path.exists():
            skipped.append(f"{paper_id}（没有草稿）")
            continue
        second = load_measurements(path, strict=True)
        reference = load_measurements(reference_path, strict=True)
        entry = {"paper_id": paper_id, **score_pair(reference, second)}
        rows.append(entry)
        strict_total[0] += int(entry["tp"]); strict_total[1] += int(entry["fp"]); strict_total[2] += int(entry["fn"])
        relaxed_total[0] += int(entry["relaxed_tp"])
        relaxed_total[1] += int(entry["n_prefill"]) - int(entry["relaxed_tp"])
        relaxed_total[2] += int(entry["n_draft"]) - int(entry["relaxed_tp"])

    if not rows:
        print("没有可比的预填文件。")
        return 1

    strict = PRF(*strict_total)
    relaxed = PRF(*relaxed_total)
    total = {
        "paper_id": "ALL",
        "n_draft": sum(int(row["n_draft"]) for row in rows),
        "n_prefill": sum(int(row["n_prefill"]) for row in rows),
        "tp": strict.tp, "fp": strict.fp, "fn": strict.fn,
        "precision": round(strict.precision, 4), "recall": round(strict.recall, 4),
        "f1": round(strict.f1, 4),
        "relaxed_tp": relaxed.tp, "relaxed_precision": round(relaxed.precision, 4),
        "relaxed_recall": round(relaxed.recall, 4), "relaxed_f1": round(relaxed.f1, 4),
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows + [total])

    print(f"AI-prefill vs draft（模型对照，不是人工 IAA）-> {out}")
    for row in rows + [total]:
        print(f"  {row['paper_id']:6s} strict F1={row['f1']:.3f}  relaxed F1={row['relaxed_f1']:.3f}  "
              f"(draft {row['n_draft']} / prefill {row['n_prefill']})")
    for note in skipped:
        print(f"  跳过 {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
