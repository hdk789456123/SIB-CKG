"""Train and evaluate property models from extraction runs (plan v2, R3b).

Usage:
    python scripts/train_property_models.py --run-dir outputs/runs/<run_id> --property specific_capacity
Writes grouped CV results, a model card, interval/point models, and reproducible
SHAP plots/sample tables to outputs/ml/<property>/. Unsupported SHAP is labelled as a
non-SHAP permutation fallback; it does not count toward the four-plot SHAP target.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pickle
import sys
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.llm_extraction.schemas import (  # noqa: E402
    MaterialRecord,
    MeasurementRecord,
)
from backend.infrastructure.ml.dataset import build_table  # noqa: E402
from backend.infrastructure.ml.explain import explain_model  # noqa: E402
from backend.infrastructure.ml.train import (  # noqa: E402
    cross_validate,
    fit_quantile_models,
    gradient_boosting,
    validate_quantile_intervals,
)


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.exists() else []


def _sha256(path: Path) -> str | None:
    if not path.exists():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _json_finite(value):
    """Represent undefined held-out R² as JSON null, never the nonstandard NaN token."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _json_finite(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_finite(item) for item in value]
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run-dir", action="append", required=True)
    parser.add_argument("--property", default="specific_capacity")
    parser.add_argument("--include-ungrounded", action="store_true", help="data-quality ablation")
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--explain-max-samples", type=int, default=200)
    args = parser.parse_args(argv)

    records, materials, sources, record_sources = [], [], [], []
    for run_dir in map(Path, args.run_dir):
        run_records = [MeasurementRecord.model_validate(r) for r in _jsonl(run_dir / "predictions.jsonl")]
        records += run_records
        materials += [MaterialRecord.model_validate(r) for r in _jsonl(run_dir / "materials.jsonl")]
        manifest_path = run_dir / "manifest.json"
        manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
        record_sources += [{
            "source_run_dir": str(run_dir.resolve()), "source_prediction_row": index,
            "source_paper_run_dir": manifest.get("paper_sources", {}).get(record.paper_id, str(run_dir.resolve())),
        } for index, record in enumerate(run_records)]
        sources.append({
            "run_dir": str(run_dir.resolve()),
            "postprocess_version": manifest.get("postprocess_version"),
            "corpus_complete": manifest.get("corpus_complete"),
            "sha256": {name: _sha256(run_dir / name) for name in (
                "predictions.jsonl", "materials.jsonl", "manifest.json",
            )},
        })
    table = build_table(records, materials, property_name=args.property, require_grounded=not args.include_ungrounded)
    if table.X.shape[0] < 30 or table.groups.nunique() < 5:
        print(f"too little data to model: {table.X.shape[0]} rows, {table.groups.nunique()} papers; dropped={table.dropped}")
        return 1
    out_dir = Path(args.out_dir) if args.out_dir else PROJECT_ROOT / "outputs/ml" / args.property
    out_dir.mkdir(parents=True, exist_ok=True)
    results = cross_validate(table.X, table.y, table.groups, seed=args.seed, weights=table.weights)
    intervals, interval_rows, interval_papers = validate_quantile_intervals(
        table.X, table.y, table.groups, seed=args.seed, weights=table.weights,
    )
    model = gradient_boosting(args.seed).fit(table.X, table.y, sample_weight=table.weights)
    modelling_rows = table.meta.copy()
    modelling_rows.insert(0, "training_row_position", range(len(table.X)))
    for column in ("source_run_dir", "source_prediction_row", "source_paper_run_dir"):
        modelling_rows[column] = [record_sources[position][column] for position in modelling_rows["source_record_position"]]
    modelling_rows["target"] = table.y.to_numpy()
    modelling_rows["sample_weight"] = table.weights.to_numpy()
    for feature in table.X.columns:
        modelling_rows[f"feature:{feature}"] = table.X[feature].to_numpy()
    modelling_rows.to_csv(out_dir / "modelling_table.csv", index=False)
    provenance_columns = [column for column in modelling_rows if column not in interval_rows and not column.startswith("feature:")]
    interval_rows = interval_rows.merge(
        modelling_rows[["training_row_position", *provenance_columns]], on="training_row_position", validate="one_to_one",
    )
    interval_rows.to_csv(out_dir / "interval_oof_predictions.csv", index=False)
    interval_papers.to_csv(out_dir / "interval_paper_metrics.csv", index=False)
    intervals["artifacts"] = {"out_of_fold_predictions": "interval_oof_predictions.csv",
                              "per_paper_metrics": "interval_paper_metrics.csv"}
    (out_dir / "interval_validation.json").write_text(
        json.dumps(_json_finite(intervals), ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8",
    )
    explanation = explain_model(
        model, table.X, table.y, out_dir, sample_metadata=table.meta,
        seed=args.seed, max_samples=args.explain_max_samples,
    )
    (out_dir / "cv_results.json").write_text(json.dumps(
        _json_finite({"rows": int(table.X.shape[0]), "papers": int(table.groups.nunique()), "dropped": table.dropped, "cv": results}),
        indent=2, allow_nan=False), encoding="utf-8")
    with (out_dir / "model.pkl").open("wb") as handle:
        pickle.dump(fit_quantile_models(table.X, table.y, seed=args.seed, weights=table.weights), handle)
    with (out_dir / "point_model.pkl").open("wb") as handle:
        pickle.dump(model, handle)
    from sklearn.model_selection import GroupKFold

    folds = [
        {"fold": index + 1,
         "train_papers": sorted(table.groups.iloc[train].unique()),
         "test_papers": sorted(table.groups.iloc[test].unique())}
        for index, (train, test) in enumerate(GroupKFold(n_splits=5).split(table.X, table.y, table.groups))
    ]
    training_record_positions = table.meta["source_record_position"].astype(int).tolist()
    training_units = sorted({records[position].unit for position in training_record_positions if records[position].unit})
    model_card = {
        "created_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "task": {"type": "regression", "property": args.property, "unit": training_units},
        "rows": len(table.X), "papers": int(table.groups.nunique()), "dropped": table.dropped,
        "sources": sources, "seed": args.seed,
        "library_versions": {name: version(name) for name in ("numpy", "pandas", "scikit-learn", "matplotlib")},
        "data_filter": "grounded + plausible" if not args.include_ungrounded else "all grounding states, plausible only",
        "validation": {"splitter": "GroupKFold", "group": "paper_id", "folds": folds,
                       "train_test_papers_disjoint": all(not set(f["train_papers"]) & set(f["test_papers"]) for f in folds),
                       "scores": results,
                       "ridge_alpha_selection": "12 fixed alphas, inner 3-fold paper GroupKFold, training weights and weighted validation MAE; inner-fold imputation and scaling",
                       "intervals": {"artifact": "interval_validation.json", **intervals},
                       "imputation": "training-fold medians for imputed models; native missing-value routes for HistGradientBoosting"},
        "weights": {"applied_to": ["CV training folds", "inner grouped Ridge alpha selection",
                                      "held-out quantile training folds", "final point model", "final quantile models"],
                    "source": "confidence_weight(grounding_status, grounding_similarity)",
                    "interpretation": "heuristic text-grounding/similarity proxy, not a calibrated probability of record correctness; fail/partial records are retained only in the explicit include-ungrounded ablation",
                    "min": float(table.weights.min()), "max": float(table.weights.max()),
                    "sum": float(table.weights.sum()), "non_unit_rows": int((table.weights != 1).sum()),
                    "validation_metrics": "unweighted held-out MAE and R²"},
        "feature_builder": "backend.infrastructure.ml.features.featurize",
        "code_sha256": {str(path): _sha256(PROJECT_ROOT / path) for path in (
            Path("backend/infrastructure/ml/features.py"), Path("backend/infrastructure/ml/dataset.py"),
            Path("backend/infrastructure/ml/train.py"), Path("backend/infrastructure/ml/explain.py"),
        )},
        "features": list(table.X.columns), "explanation": explanation,
        "models": {"point": "point_model.pkl", "prediction_intervals": "model.pkl"},
        "interpretation": "associations in the fitted model; no causal or new-material discovery claim",
    }
    (out_dir / "model_card.json").write_text(
        json.dumps(_json_finite(model_card), ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({name: {key: value for key, value in scores.items() if key != "alpha_selection"}
                      for name, scores in results.items()}, indent=2))
    print(f"held-out interval validation: {json.dumps(intervals['summary'])}")
    print(f"explanation: method={explanation['method']}, figures={explanation['figure_count']}, "
          f"four SHAP plots complete={explanation['shap_four_figures_complete']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
