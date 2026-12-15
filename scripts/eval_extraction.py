"""Evaluate extracted measurement records against the gold standard (plan v2, R0).

Outputs (in ``--out-dir``):

* ``metrics.json``           strict + relaxed micro P/R/F1, per-property scores,
                             condition accuracy and paper-level bootstrap 95% CI
* ``per_property.csv``       thesis-ready table (strict mode)
* ``errors.csv``             every strict-mode error with an error category:
                             ``wrong_material`` (value right, material wrong),
                             ``value_off`` (same paper/property, value off by <= 10%),
                             ``wrong_property`` (value exists in gold under another property),
                             ``missed`` (FN, nothing close) / ``spurious`` (FP, nothing close)

Usage:
    python scripts/eval_extraction.py --pred outputs/eval/regex_baseline/predictions.jsonl \
        --split test --out-dir outputs/eval/regex_baseline/test
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.extraction_io import (  # noqa: E402
    load_gold_measurements,
    load_gold_paper_ids,
    load_measurements,
    restrict_to_papers,
)
from backend.infrastructure.eval.matching import (  # noqa: E402
    match_records,
    relative_error,
)
from backend.infrastructure.eval.metrics import (  # noqa: E402
    evaluate_measurements,
    is_combined_mention,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import (  # noqa: E402
    MeasurementRecord,
)

NEAR_VALUE_TOLERANCE = 0.10


def categorize_errors(
    gold: list[MeasurementRecord], pred: list[MeasurementRecord]
) -> list[dict[str, object]]:
    strict = match_records(gold, pred, mode="strict")
    relaxed = match_records(gold, pred, mode="relaxed")
    relaxed_gold = {id(pair.gold) for pair in relaxed.pairs}
    relaxed_pred = {id(pair.pred) for pair in relaxed.pairs}

    rows: list[dict[str, object]] = []
    for record in strict.unmatched_gold:
        if id(record) in relaxed_gold:
            category = "wrong_material"
        elif any(
            p.paper_id == record.paper_id
            and p.property == record.property
            and relative_error(record.value, p.value) <= NEAR_VALUE_TOLERANCE
            for p in pred
        ):
            category = "value_off"
        else:
            category = "missed"
        rows.append(_error_row("FN", category, record))
    for record in strict.unmatched_pred:
        if id(record) in relaxed_pred:
            category = "wrong_material"
        elif any(
            g.paper_id == record.paper_id
            and g.property != record.property
            and relative_error(g.value, record.value) <= 0.01
            for g in gold
        ):
            category = "wrong_property"
        elif any(
            g.paper_id == record.paper_id
            and g.property == record.property
            and relative_error(g.value, record.value) <= NEAR_VALUE_TOLERANCE
            for g in gold
        ):
            category = "value_off"
        else:
            category = "spurious"
        rows.append(_error_row("FP", category, record))
    return rows


def _error_row(kind: str, category: str, record: MeasurementRecord) -> dict[str, object]:
    return {
        "kind": kind,
        "category": category,
        "paper_id": record.paper_id,
        "property": record.property,
        "value": record.value,
        "material_mention": record.material_mention,
        "formula": record.formula or "",
        "c_rate": record.c_rate,
        "current_density_mA_g": record.current_density_mA_g,
        "cycle_number": record.cycle_number,
        "voltage_low_V": record.voltage_low_V,
        "voltage_high_V": record.voltage_high_V,
        "evidence_quote": (record.evidence_quote or "")[:300],
    }


def write_per_property_csv(report: dict[str, object], path: Path) -> None:
    strict = report["strict"]
    assert isinstance(strict, dict)
    rows = [{"property": "ALL (micro)", **strict["micro"]}]
    rows += [{"property": name, **scores} for name, scores in strict["per_property"].items()]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["property", "tp", "fp", "fn", "precision", "recall", "f1"]
        )
        writer.writeheader()
        writer.writerows(rows)


def load_paper_families(gold_dir: Path, paper_ids: list[str]) -> dict[str, str]:
    """Map paper id -> family from papers.csv so scores can be split by cathode family."""
    path = gold_dir / "papers.csv"
    if not path.exists():
        return {}
    wanted = set(paper_ids)
    families: dict[str, str] = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            paper_id = str(row.get("paper_id", ""))
            family = str(row.get("family", "")).strip()
            if paper_id in wanted and family:
                families[paper_id] = family
    return families


def write_per_family_csv(report: dict[str, object], path: Path) -> None:
    strict = report["strict"]
    assert isinstance(strict, dict)
    rows = [
        {"family": name, **scores}
        for name, scores in strict.get("per_family", {}).items()  # type: ignore[union-attr]
    ]
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["family", "tp", "fp", "fn", "precision", "recall", "f1"]
        )
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pred", required=True, help="predictions (.jsonl or .csv)")
    parser.add_argument("--gold-dir", default=str(PROJECT_ROOT / "data/gold"))
    parser.add_argument("--split", default="test", choices=["dev", "test", "all"])
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--bootstrap", type=int, default=1000)
    parser.add_argument(
        "--dedup-projection",
        default="both",
        choices=["raw", "dedup", "both"],
        help="score repeated extractions as-is (raw), folded (dedup), or report both",
    )
    parser.add_argument(
        "--combined",
        default="exclude",
        choices=["exclude", "include"],
        help="gold rows whose label covers several samples: own bucket, or ordinary rows",
    )
    args = parser.parse_args(argv)

    gold_dir = Path(args.gold_dir)
    paper_ids = load_gold_paper_ids(gold_dir, args.split)
    gold = load_gold_measurements(gold_dir, args.split)
    if not gold:
        print(f"no gold measurements for split={args.split!r} in {gold_dir}; annotate first.")
        return 1
    pred = restrict_to_papers(load_measurements(Path(args.pred), strict=False), paper_ids)
    paper_family = load_paper_families(gold_dir, paper_ids)
    exclude_combined = args.combined == "exclude"

    report = evaluate_measurements(
        gold,
        pred,
        bootstrap_iterations=args.bootstrap,
        paper_family=paper_family,
        exclude_combined=exclude_combined,
        dedup_projection=args.dedup_projection != "raw",
    )
    report.update({"pred_path": args.pred, "split": args.split, "papers": paper_ids})

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_per_property_csv(report, out_dir / "per_property.csv")
    write_per_family_csv(report, out_dir / "per_family.csv")
    scored_gold = (
        [record for record in gold if not is_combined_mention(record.material_mention)]
        if exclude_combined
        else gold
    )
    errors = categorize_errors(scored_gold, pred)
    if errors:
        with (out_dir / "errors.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(errors[0]))
            writer.writeheader()
            writer.writerows(errors)

    for mode in ("strict", "relaxed"):
        section = report[mode]
        assert isinstance(section, dict)
        micro = section["micro"]
        ci = section.get("bootstrap_95ci", {})
        print(
            f"[{mode:7s}] P={micro['precision']:.3f} R={micro['recall']:.3f} F1={micro['f1']:.3f} "
            f"(F1 95% CI {ci.get('f1_ci_low', float('nan')):.3f}-{ci.get('f1_ci_high', float('nan')):.3f}) "
            f"tp={micro['tp']} fp={micro['fp']} fn={micro['fn']}"
        )
    dedup_section = report.get("dedup")
    if isinstance(dedup_section, dict):
        micro = dedup_section["strict"]["micro"]  # type: ignore[index]
        print(
            f"[dedup  ] P={micro['precision']:.3f} R={micro['recall']:.3f} F1={micro['f1']:.3f} "
            f"tp={micro['tp']} fp={micro['fp']} fn={micro['fn']} pred={dedup_section['n_pred']}"
        )
    combined = report.get("combined", {})
    if isinstance(combined, dict) and combined.get("gold_total"):
        print(
            f"[combined] {combined.get('matched', 0)}/{combined['gold_total']} 命中"
            f"（{'不计入' if combined['excluded'] else '计入'} P/R/F1）"
        )
    print(f"gold={len(gold)} pred={len(pred)} papers={len(paper_ids)} -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
