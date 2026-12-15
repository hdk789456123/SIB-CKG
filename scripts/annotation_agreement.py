"""Inter-annotator agreement between the gold drafts and a blind re-annotation (plan v2, R0).

Treats the first annotation as the reference and the second as a prediction, then reuses
the evaluation matcher (1% relative value tolerance, strict = sample must agree, relaxed =
sample ignored). Reports per paper and micro totals as F1 (Dice), which is symmetric and
is the "一致率" reported in the thesis.

Usage:
    python scripts/annotation_agreement.py --reannotation data/gold/reannotation
    python scripts/annotation_agreement.py --papers P058,P089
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
    "paper_id", "n_original", "n_second",
    "tp", "fp", "fn", "precision", "recall", "f1",
    "relaxed_tp", "relaxed_precision", "relaxed_recall", "relaxed_f1",
]


def score_pair(reference, second) -> dict[str, object]:
    strict = prf_from_match(match_records(reference, second, mode="strict"))
    relaxed = prf_from_match(match_records(reference, second, mode="relaxed"))
    return {
        "n_original": len(reference),
        "n_second": len(second),
        "tp": strict.tp, "fp": strict.fp, "fn": strict.fn,
        "precision": round(strict.precision, 4),
        "recall": round(strict.recall, 4),
        "f1": round(strict.f1, 4),
        "relaxed_tp": relaxed.tp,
        "relaxed_precision": round(relaxed.precision, 4),
        "relaxed_recall": round(relaxed.recall, 4),
        "relaxed_f1": round(relaxed.f1, 4),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--original", default=str(PROJECT_ROOT / "data/gold/drafts"))
    parser.add_argument("--reannotation", default=str(PROJECT_ROOT / "data/gold/reannotation"))
    parser.add_argument("--papers", help="comma-separated ids; default all filled templates")
    parser.add_argument("--out", help="CSV path; default <reannotation>/agreement.csv")
    args = parser.parse_args(argv)

    original_dir = Path(args.original)
    reannotation_dir = Path(args.reannotation)
    if args.papers:
        paths = [reannotation_dir / f"{part.strip()}_reannotation.csv" for part in args.papers.split(",")]
    else:
        paths = sorted(reannotation_dir.glob("*_reannotation.csv"))

    rows: list[dict[str, object]] = []
    skipped: list[str] = []
    strict_total = [0, 0, 0]
    relaxed_total = [0, 0, 0]
    for path in paths:
        paper_id = path.name.removesuffix("_reannotation.csv")
        if not path.exists():
            skipped.append(f"{paper_id}（没有复标文件）")
            continue
        second = load_measurements(path, strict=True)
        if not second:
            skipped.append(f"{paper_id}（模板为空）")
            continue
        reference = load_measurements(original_dir / f"{paper_id}_draft.csv", strict=True)
        entry = {"paper_id": paper_id, **score_pair(reference, second)}
        rows.append(entry)
        strict_total[0] += int(entry["tp"]); strict_total[1] += int(entry["fp"]); strict_total[2] += int(entry["fn"])
        relaxed_total[0] += int(entry["relaxed_tp"])
        # relaxed fp/fn are not stored separately; recompute from counts
        relaxed_total[1] += int(entry["n_second"]) - int(entry["relaxed_tp"])
        relaxed_total[2] += int(entry["n_original"]) - int(entry["relaxed_tp"])

    if not rows:
        print("没有可评的复标文件。先运行 make_reannotation_template.py 并请人填写。")
        for note in skipped:
            print(f"  跳过 {note}")
        return 1

    strict = PRF(*strict_total)
    relaxed = PRF(*relaxed_total)
    total = {
        "paper_id": "ALL",
        "n_original": sum(int(row["n_original"]) for row in rows),
        "n_second": sum(int(row["n_second"]) for row in rows),
        "tp": strict.tp, "fp": strict.fp, "fn": strict.fn,
        "precision": round(strict.precision, 4), "recall": round(strict.recall, 4),
        "f1": round(strict.f1, 4),
        "relaxed_tp": relaxed.tp, "relaxed_precision": round(relaxed.precision, 4),
        "relaxed_recall": round(relaxed.recall, 4), "relaxed_f1": round(relaxed.f1, 4),
    }

    out = Path(args.out) if args.out else reannotation_dir / "agreement.csv"
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows + [total])

    print(f"复标一致率（{len(rows)} 篇）-> {out}")
    for row in rows + [total]:
        print(f"  {row['paper_id']:6s} strict F1={row['f1']:.3f}  relaxed F1={row['relaxed_f1']:.3f}  "
              f"(orig {row['n_original']} / second {row['n_second']})")
    for note in skipped:
        print(f"  跳过 {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
