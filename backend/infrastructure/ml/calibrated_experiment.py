"""Fixed CPU quantile experiment with separate fit, calibration and test APIs.

These are retrospective candidates over extracted values, not production predictors,
new blind tests, experimental correctness certification or coverage guarantees.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor

from backend.infrastructure.ml.calibration import (
    SOURCE_ANCHOR_FIELDS,
    GroupCalibration,
    apply_group_calibration,
    canonical_sha256,
    fit_group_calibration,
    interval_metrics,
)

BUNDLE_VERSION = "r3b_calibrated_experiment_candidate_v1"
EXPERIMENT_STATUS = {
    "artifact_status": "candidate_only", "protocol_status": "retrospective_protocol_candidate",
    "quality_certified": False, "gpu_training_authorized": False,
    "new_blind_test": False, "production_predictor_integrated": False,
}
FIXED_QUANTILE_PARAMETERS = {
    "n_estimators": 200, "max_depth": 3, "learning_rate": 0.1,
    "subsample": 1.0, "loss": "quantile",
}
_IDENTITY_COLUMNS = ("source_row_id", "group_id", "paper_id", "source_sha256")


@dataclass(frozen=True)
class Partition:
    role: str
    features: pd.DataFrame
    targets: pd.Series
    sources: pd.DataFrame
    weights: pd.Series | None = None


@dataclass(frozen=True)
class FittedQuantiles:
    models: Mapping[str, Any]
    medians: pd.Series
    columns: tuple[str, ...]
    seed: int
    fit_sources: pd.DataFrame
    fit_metadata: Mapping[str, Any]


@dataclass(frozen=True)
class CalibratedQuantiles:
    fitted: FittedQuantiles
    calibration: GroupCalibration
    calibration_sources: pd.DataFrame
    calibration_metadata: Mapping[str, Any]
    version: str = BUNDLE_VERSION


@dataclass(frozen=True)
class Evaluation:
    predictions: pd.DataFrame
    group_metrics: pd.DataFrame
    summary: Mapping[str, Any]


def _anchor(row: Mapping[str, object]) -> tuple[str, ...]:
    return (str(row.get("paper_id") or "").strip(), *(
        "" if row.get(field) is None else str(row[field]).strip() for field in SOURCE_ANCHOR_FIELDS
    ))


def partition_from_rows(
    rows: Sequence[Mapping[str, object]], memberships: Sequence[Mapping[str, Any]],
    feature_columns: Sequence[str], role: str,
) -> Partition:
    """Join by source anchors, never by CSV position; parse only the requested role."""
    if role not in {"fit", "calibration", "test"}:
        raise ValueError("partition role must be fit, calibration or test")
    by_anchor = {}
    for row in rows:
        key = _anchor(row)
        if key in by_anchor:
            raise ValueError("ambiguous modelling source anchors")
        by_anchor[key] = row
    sources, features, targets, weights = [], [], [], []
    selected = sorted((row for row in memberships if row["split"] == role), key=lambda row: row["source_row_id"])
    for member in selected:
        row = by_anchor.get(_anchor(member))
        if row is None:
            raise ValueError("membership source anchors are absent from modelling table")
        source = {key: member[key] for key in _IDENTITY_COLUMNS}
        source.update({key: member.get(key, "") for key in SOURCE_ANCHOR_FIELDS})
        sources.append(source)
        converted = {}
        for column in feature_columns:
            value = row.get(column)
            if value is None or value == "":
                converted[column] = math.nan
            else:
                number = _finite_number(value, f"{role} feature {column}")
                converted[column] = number
        features.append(converted)
        targets.append(_finite_number(row.get("target"), f"{role} target"))
        if role == "fit":
            weights.append(_finite_number(row.get("sample_weight", 1.0), "fit sample weight"))
    index = [row["source_row_id"] for row in sources]
    return Partition(role, pd.DataFrame(features, index=index, columns=feature_columns),
                     pd.Series(targets, index=index, dtype=float), pd.DataFrame(sources, index=index),
                     pd.Series(weights, index=index, dtype=float) if role == "fit" else None)


def _finite_number(value: object, label: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{label} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"{label} must be a finite number") from error
    if not math.isfinite(number):
        raise ValueError(f"{label} must be a finite number")
    return number


def _ordered(partition: Partition, role: str, columns: Sequence[str]) -> Partition:
    if partition.role != role:
        raise ValueError(f"expected {role} partition; received {partition.role}")
    if not columns or len(columns) != len(set(columns)) or any(not c.startswith("feature:") for c in columns):
        raise ValueError("a frozen, unique feature-only schema is required")
    if {"feature:target", "feature:sample_weight"} & set(columns):
        raise ValueError("target and sample weight cannot be features")
    index = list(partition.sources.index)
    if not index or any(not isinstance(value, str) or not value for value in index) or len(index) != len(set(index)):
        raise ValueError("source row identities must be nonempty and unique")
    ids = sorted(index)
    if set(partition.features.index) != set(ids) or set(partition.targets.index) != set(ids):
        raise ValueError("feature, target and source identities do not align")
    if not partition.features.index.is_unique or not partition.targets.index.is_unique:
        raise ValueError("feature and target row identities must be unique")
    if not set(_IDENTITY_COLUMNS) <= set(partition.sources.columns):
        raise ValueError("partition is missing source identity columns")
    sources = partition.sources.loc[ids].copy()
    if sources["source_row_id"].tolist() != ids:
        raise ValueError("source row identity column does not match index")
    for key in _IDENTITY_COLUMNS:
        if any(not isinstance(value, str) or not value.strip() for value in sources[key]):
            raise ValueError(f"missing partition identity: {key}")
    if any(not re.fullmatch(r"[0-9a-f]{64}", value) for value in sources["source_sha256"]):
        raise ValueError("source PDF SHA256 must be a canonical digest")
    for identity in ("paper_id", "source_sha256"):
        if sources.groupby(identity)["group_id"].nunique().gt(1).any():
            raise ValueError(f"one {identity} cannot count as multiple independent groups")
    if sources.groupby("paper_id")["source_sha256"].nunique().gt(1).any():
        raise ValueError("one paper identity cannot have conflicting source PDF SHA")
    if set(partition.features.columns) != set(columns) or not partition.features.columns.is_unique:
        raise ValueError("partition features differ from frozen schema")
    try:
        frame = partition.features.loc[ids, list(columns)].astype(float)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("features must be numeric or missing") from error
    if np.isinf(frame.to_numpy()).any():
        raise ValueError("features must not contain infinity")
    targets = pd.Series([_finite_number(value, f"{role} target") for value in partition.targets.loc[ids]], index=ids)
    weights = None
    if role == "fit":
        if partition.weights is None or not partition.weights.index.is_unique or set(partition.weights.index) != set(ids):
            raise ValueError("fit weights must align with source identities")
        weights = pd.Series([_finite_number(value, "fit sample weight") for value in partition.weights.loc[ids]], index=ids)
        if ((weights < 0) | (weights > 1)).any() or weights.sum() <= 0:
            raise ValueError("fit weights must be between zero and one with positive total")
    return Partition(role, frame, targets, sources, weights)


def _disjoint(left: pd.DataFrame, right: pd.DataFrame) -> None:
    for column in _IDENTITY_COLUMNS:
        if set(left[column]) & set(right[column]):
            raise ValueError(f"source leakage between partitions: {column}")


def _fixed_models(seed: int) -> dict[str, Any]:
    return {key: GradientBoostingRegressor(**FIXED_QUANTILE_PARAMETERS, alpha=alpha, random_state=seed)
            for key, alpha in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9))}


def fit_quantiles(
    fit: Partition, feature_columns: Sequence[str], *, seed: int, min_fit_groups: int = 5,
) -> FittedQuantiles:
    """Only this function fits estimators; its signature accepts fit data only."""
    if type(seed) is not int or type(min_fit_groups) is not int or min_fit_groups < 1:
        raise ValueError("seed and positive group minimum must be integers")
    fit = _ordered(fit, "fit", feature_columns)
    if fit.sources["group_id"].nunique() < min_fit_groups:
        raise ValueError("too few independent fit groups")
    medians = fit.features.median().fillna(0.0)
    if not np.isfinite(medians.to_numpy()).all():
        raise ValueError("fit medians must be finite")
    filled = fit.features.fillna(medians)
    models = _fixed_models(seed)
    for model in models.values():
        model.fit(filled, fit.targets, sample_weight=fit.weights)
    metadata = {
        "rows": len(filled), "groups": int(fit.sources["group_id"].nunique()),
        "all_missing_features": fit.features.columns[fit.features.isna().all()].tolist(),
        "medians": medians.to_dict(), "imputation_scope": "fit only; all-missing columns use zero",
        "weight_scope": "fit only; heuristic extraction weights, not calibrated correctness probabilities",
        "weight_min": float(fit.weights.min()), "weight_max": float(fit.weights.max()),
        "weight_sum": float(fit.weights.sum()), "weights_are_features": False,
        "source_identity_sha256": canonical_sha256(fit.sources.to_dict("records")),
    }
    return FittedQuantiles(models, medians, tuple(feature_columns), seed, fit.sources, metadata)


def _predict(fitted: FittedQuantiles, partition: Partition) -> pd.DataFrame:
    filled = partition.features.reindex(columns=fitted.columns).fillna(fitted.medians)
    values = {}
    for name in ("p10", "p50", "p90"):
        prediction = np.asarray(fitted.models[name].predict(filled), dtype=float)
        if prediction.shape != (len(filled),) or not np.isfinite(prediction).all():
            raise ValueError("quantile predictions must be one-dimensional finite values")
        values[name] = prediction
    rows = partition.sources.copy()
    rows["target"] = partition.targets
    rows["split"] = partition.role
    for name, value in values.items():
        rows[name] = value
    rows["raw_crossed"] = rows["p10"] > rows["p90"]
    rows["raw_median_outside_bounds"] = (rows["p50"] < rows["p10"]) | (rows["p50"] > rows["p90"])
    rows["effective_low"] = np.minimum(rows["p10"], rows["p50"])
    rows["effective_high"] = np.maximum(rows["p90"], rows["p50"])
    rows["bounds_adjusted"] = (rows["effective_low"] != rows["p10"]) | (rows["effective_high"] != rows["p90"])
    return rows


def _evaluate(rows: pd.DataFrame, calibration: GroupCalibration) -> Evaluation:
    rows = rows.copy()
    low, high = apply_group_calibration(rows["effective_low"], rows["effective_high"], calibration)
    rows["calibrated_low"], rows["calibrated_high"] = low, high
    groups = []
    for prefix, low_key, high_key in (("raw", "p10", "p90"),
                                     ("effective", "effective_low", "effective_high"),
                                     ("calibrated", "calibrated_low", "calibrated_high")):
        rows[f"{prefix}_covered"] = (rows["target"] >= rows[low_key]) & (rows["target"] <= rows[high_key])
        rows[f"{prefix}_width"] = rows[high_key] - rows[low_key]
        if not np.isfinite(rows[f"{prefix}_width"]).all():
            raise ValueError("derived interval width must be finite")
    for identity, group in rows.groupby("group_id", sort=True):
        record = {"group_id": identity, "split": group["split"].iloc[0], "rows": len(group),
                  "paper_ids": sorted(set(group["paper_id"])), "pdf_sha256": sorted(set(group["source_sha256"])),
                  "raw_crossed_count": int(group["raw_crossed"].sum()),
                  "point_mae": float(np.abs(group["target"] - group["p50"]).mean())}
        for prefix in ("raw", "effective", "calibrated"):
            record[f"{prefix}_coverage"] = float(group[f"{prefix}_covered"].mean())
            record[f"{prefix}_whole_group_covered"] = bool(group[f"{prefix}_covered"].all())
            record[f"{prefix}_mean_width"] = float(group[f"{prefix}_width"].mean())
        groups.append(record)
    group_frame = pd.DataFrame(groups)
    errors = np.abs(rows["target"].to_numpy() - rows["p50"].to_numpy())
    if not np.isfinite(errors).all():
        raise ValueError("point errors must be finite")
    rows["point_absolute_error"] = errors
    group_errors = rows.groupby("group_id")["point_absolute_error"].mean()
    summary = {
        "rows": len(rows), "groups": len(group_frame),
        "raw_crossed_count": int(rows["raw_crossed"].sum()),
        "raw_crossed_fraction": float(rows["raw_crossed"].mean()),
        "raw_median_outside_bounds_count": int(rows["raw_median_outside_bounds"].sum()),
        "raw_median_outside_bounds_fraction": float(rows["raw_median_outside_bounds"].mean()),
        "bounds_adjusted_count": int(rows["bounds_adjusted"].sum()),
        "bounds_adjusted_fraction": float(rows["bounds_adjusted"].mean()),
        "point_mae": float(np.mean(errors)), "macro_group_point_mae": float(group_errors.mean()),
        "raw": {"row_coverage": float(rows["raw_covered"].mean()),
                "macro_group_coverage": float(group_frame["raw_coverage"].mean()),
                "whole_group_coverage": float(group_frame["raw_whole_group_covered"].mean()),
                "mean_signed_width": float(rows["raw_width"].mean()),
                "width_interpretation": "signed p90-p10; negative values identify crossed raw quantiles"},
        "effective": interval_metrics(rows["target"], rows["effective_low"], rows["effective_high"], rows["group_id"]),
        "calibrated": interval_metrics(rows["target"], rows["calibrated_low"], rows["calibrated_high"], rows["group_id"]),
    }
    canonical_sha256(summary)  # Refuse non-finite derived statistics before export.
    return Evaluation(rows, group_frame, summary)


def calibrate_quantiles(
    fitted: FittedQuantiles, calibration: Partition, *, coverage: float = 0.8, min_groups: int = 20,
) -> tuple[CalibratedQuantiles, Evaluation]:
    """Freeze fitted estimators before computing one offset from calibration only."""
    calibration = _ordered(calibration, "calibration", fitted.columns)
    _disjoint(fitted.fit_sources, calibration.sources)
    rows = _predict(fitted, calibration)
    offset = fit_group_calibration(rows["target"], rows["effective_low"], rows["effective_high"],
                                   rows["group_id"], coverage=coverage, min_groups=min_groups)
    evaluation = _evaluate(rows, offset)
    metadata = {"rows": len(rows), "groups": offset.n_groups,
                "source_identity_sha256": canonical_sha256(calibration.sources.to_dict("records")),
                "offset_scope": "calibration groups only; estimators and fit medians remain frozen"}
    bundle = CalibratedQuantiles(fitted, offset, calibration.sources, metadata)
    return bundle, evaluation


def evaluate_test(bundle: CalibratedQuantiles, test: Partition) -> Evaluation:
    """Evaluate frozen models/offset; this function does not refit or recalibrate."""
    test = _ordered(test, "test", bundle.fitted.columns)
    _disjoint(bundle.fitted.fit_sources, test.sources)
    _disjoint(bundle.calibration_sources, test.sources)
    return _evaluate(_predict(bundle.fitted, test), bundle.calibration)


def model_metadata(bundle: CalibratedQuantiles) -> dict[str, Any]:
    return {
        **EXPERIMENT_STATUS, "bundle_version": bundle.version,
        "model_type": "sklearn.ensemble.GradientBoostingRegressor",
        "parameters": {**FIXED_QUANTILE_PARAMETERS, "seed": bundle.fitted.seed,
                       "quantiles": {"p10": 0.1, "p50": 0.5, "p90": 0.9}},
        "features": list(bundle.fitted.columns), "fit": dict(bundle.fitted.fit_metadata),
        "calibration": {**dict(bundle.calibration_metadata), **asdict(bundle.calibration)},
        "bound_policy": "effective_low=min(p10,p50); effective_high=max(p90,p50); then expand both sides by calibration quantile",
        "interpretation": "retrospective extracted-value experiment; no experimental correctness or coverage guarantee",
    }
