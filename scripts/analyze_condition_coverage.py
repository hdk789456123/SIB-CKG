"""Condition-space coverage report for an extraction run (plan v2, R3b / thesis chapter 4).

Reports which (current density x upper cut-off voltage x cycle number) cells hold measurements
and which are empty inside the observed bounding box, so thin regions of the design space are
visible instead of hidden behind a single record count.

Usage:
    python scripts/analyze_condition_coverage.py --run-dir outputs/runs/<id>
    python scripts/analyze_condition_coverage.py --pred outputs/runs/<id>/predictions_grounded.jsonl --plot
    python scripts/analyze_condition_coverage.py --run-dir outputs/runs/<id> --all-properties
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.coverage import CURRENT_UNITS, analyse_coverage  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord  # noqa: E402


def load_records(path: Path) -> list[MeasurementRecord]:
    records: list[MeasurementRecord] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(MeasurementRecord.model_validate_json(line))
    return records


def _plot(frame, path: Path) -> bool:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    observed = frame[frame["kind"] == "observed"]
    units = [unit for unit in CURRENT_UNITS if unit in set(observed["current_unit"])]
    if not units:
        return False
    figure, axes = plt.subplots(1, len(units), figsize=(7 * len(units), 5), squeeze=False)

    def label_order(label: str) -> float:
        return float(str(label).split("-", 1)[0].rstrip("+"))

    for axis, unit in zip(axes[0], units, strict=True):
        subset = observed[observed["current_unit"] == unit]
        table = subset.groupby(["current_bucket", "voltage_bucket"])["count"].sum().unstack(fill_value=0)
        table = table.reindex(index=sorted(table.index, key=label_order), columns=sorted(table.columns, key=label_order))
        image = axis.imshow(table.values, aspect="auto", cmap="viridis", vmin=0)
        axis.set_xticks(range(len(table.columns)), table.columns, rotation=45, ha="right")
        axis.set_yticks(range(len(table.index)), table.index)
        axis.set_xlabel("upper cut-off voltage (V)")
        axis.set_ylabel(f"reported current ({unit})")
        axis.set_title(f"condition cells: {unit} (cycles pooled for display)")
        figure.colorbar(image, ax=axis, label="records")
    figure.tight_layout()
    figure.savefig(path, dpi=160)
    plt.close(figure)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pred", default="", help="predictions JSONL (default: <run-dir>/predictions_grounded.jsonl)")
    parser.add_argument("--run-dir", default="", help="run directory from scripts/extract_llm.py")
    parser.add_argument("--property", default="specific_capacity")
    parser.add_argument("--all-properties", action="store_true", help="ignore --property and pool every property")
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--plot", action="store_true", help="also write coverage_heatmap.png")
    args = parser.parse_args(argv)

    path = Path(args.pred) if args.pred else Path(args.run_dir) / "predictions_grounded.jsonl"
    if not path.exists():
        print(f"no predictions at {path}; run extraction first")
        return 1

    records = load_records(path)
    result = analyse_coverage(records, property_name=None if args.all_properties else args.property)
    out_dir = Path(args.out_dir) if args.out_dir else path.parent / "coverage"
    out_dir.mkdir(parents=True, exist_ok=True)
    frame = result.to_frame()
    frame.to_csv(out_dir / "coverage.csv", index=False)

    summary = {
        "file": str(path),
        "input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "current_policy": "Reported mA/g and C-rate form separate cell spaces; no reference-capacity conversion.",
        "current_bucket_edges": CURRENT_UNITS,
        "property": "all" if args.all_properties else args.property,
        "records": result.total,
        "incomplete_conditions": result.incomplete,
        "observed_cells": len(result.cells),
        "empty_cells": len(result.gaps),
        "coverage_ratio": round(result.coverage_ratio, 4),
        "empty_cell_examples": result.gaps[:20],
        "by_current_unit": {
            unit: {"records": sum(int(row["count"]) for row in result.cells if row["current_unit"] == unit),
                   "observed_cells": sum(row["current_unit"] == unit for row in result.cells),
                   "empty_cells": sum(row["current_unit"] == unit for row in result.gaps)}
            for unit in CURRENT_UNITS
        },
    }
    (out_dir / "coverage.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in summary.items() if key != "empty_cell_examples"}, ensure_ascii=False, indent=2))
    if args.plot:
        if _plot(frame, out_dir / "coverage_heatmap.png"):
            print(f"wrote {out_dir / 'coverage_heatmap.png'}")
        else:
            print("no complete condition records; no heatmap produced")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
