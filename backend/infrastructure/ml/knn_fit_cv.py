"""Fit-only source-group cross-validation for the retrospective R3b kNN baseline."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold
from sklearn.neighbors import KNeighborsRegressor

from backend.infrastructure.graph.formula import ELEMENTS
from backend.infrastructure.ml.calibrated_experiment import Partition
from backend.infrastructure.ml.calibration import GENERIC_FEATURE_COLUMNS, canonical_sha256

PROTOCOL_SEED = 20261213
N_SPLITS = 5
KNN_NEIGHBORS = 5
PINNED_PROTOCOL_MANIFEST_SHA256 = {
    "specific_capacity": "3d27c64bc376c7ef692abf7158bed801c26325beffbec2a1bbdcc744cf4c2bbd",
    "capacity_retention": "b408df2be888bf838acc02817a24594c4de9804bb6f3ce097ec1b6bf9bee8ff5",
}
PINNED_TABLE_SHA256 = {
    "specific_capacity": "0b498aa07414fd465d53310b85a841f6e337f741288230449e8c10716e577dff",
    "capacity_retention": "05e528a72d268c6f36ffcaa635c7b13bc17a49be775ce13fbca35f4cd9f7af21",
}
FIXED_FEATURE_COLUMNS = tuple(GENERIC_FEATURE_COLUMNS) + tuple(
    f"feature:el_{symbol}" for symbol in sorted(ELEMENTS)
)

# Parameters are intentionally fixed. This is a model-family comparison, not a search.
CANDIDATE_CONFIG: tuple[dict[str, Any], ...] = (
    {
        "name": "mean_baseline",
        "estimator": "sklearn.dummy.DummyRegressor",
        "parameters": {"strategy": "mean"},
        "scaling": "none",
        "fit_sample_weight": "confidence_weight",
    },
    {
        "name": "ridge",
        "estimator": "sklearn.linear_model.Ridge",
        "parameters": {"alpha": 1.0},
        "scaling": "fold_train_standardization",
        "fit_sample_weight": "confidence_weight",
    },
    {
        "name": "random_forest",
        "estimator": "sklearn.ensemble.RandomForestRegressor",
        "parameters": {
            "n_estimators": 300,
            "min_samples_leaf": 2,
            "random_state": PROTOCOL_SEED,
            "n_jobs": 1,
        },
        "scaling": "none",
        "fit_sample_weight": "confidence_weight",
    },
    {
        "name": "hist_gradient_boosting",
        "estimator": "sklearn.ensemble.HistGradientBoostingRegressor",
        "parameters": {
            "max_iter": 300,
            "max_depth": 4,
            "learning_rate": 0.05,
            "random_state": PROTOCOL_SEED,
        },
        "scaling": "none",
        "fit_sample_weight": "confidence_weight",
    },
    {
        "name": "knn",
        "estimator": "sklearn.neighbors.KNeighborsRegressor",
        "parameters": {
            "n_neighbors": KNN_NEIGHBORS,
            "weights": "uniform",
            "metric": "minkowski",
            "p": 2,
            "n_jobs": 1,
        },
        "scaling": "fold_train_standardization",
        "fit_sample_weight": "none_supported_by_sklearn_estimator",
    },
)


@dataclass(frozen=True)
class FoldPreprocessor:
    """Median imputer and scaler whose statistics come from one CV training fold."""

    columns: tuple[str, ...]
    medians: pd.Series
    means: pd.Series
    scales: pd.Series
    fit_rows: int
    all_missing_columns: tuple[str, ...]

    @classmethod
    def fit(cls, train: pd.DataFrame, columns: tuple[str, ...]) -> FoldPreprocessor:
        _validate_feature_frame(train, columns, "outer-fold train")
        if train.empty:
            raise ValueError("outer-fold training features must not be empty")
        medians = train.median(axis=0, skipna=True).fillna(0.0).astype(float)
        imputed = train.fillna(medians)
        means = imputed.mean(axis=0).astype(float)
        scales = imputed.std(axis=0, ddof=0).astype(float)
        scales = scales.replace(0.0, 1.0).fillna(1.0)
        if not np.isfinite(medians.to_numpy()).all():
            raise ValueError("fold imputation medians must be finite")
        if not np.isfinite(means.to_numpy()).all() or not np.isfinite(scales.to_numpy()).all():
            raise ValueError("fold scaler statistics must be finite")
        if (scales <= 0).any():
            raise ValueError("fold scaler scales must be positive")
        all_missing = tuple(train.columns[train.isna().all(axis=0)].tolist())
        return cls(columns, medians, means, scales, len(train), all_missing)

    def transform(self, frame: pd.DataFrame, *, scale: bool) -> pd.DataFrame:
        _validate_feature_frame(frame, self.columns, "outer-fold validation")
        imputed = frame.reindex(columns=self.columns).fillna(self.medians)
        if scale:
            imputed = (imputed - self.means) / self.scales
        if not np.isfinite(imputed.to_numpy()).all():
            raise ValueError("transformed features must be finite")
        return imputed.astype(float)

    def audit_record(self, fold: int) -> dict[str, Any]:
        return {
            "fold": fold,
            "imputation_fit_scope": "outer_fold_train_only",
            "scaler_fit_scope": "outer_fold_train_only_for_ridge_and_knn",
            "train_rows": self.fit_rows,
            "feature_count": len(self.columns),
            "imputation_medians_sha256": _series_sha256(self.medians),
            "scaler_means_sha256": _series_sha256(self.means),
            "scaler_scales_sha256": _series_sha256(self.scales),
            "all_missing_train_columns": list(self.all_missing_columns),
        }


def _series_sha256(values: pd.Series) -> str:
    payload = {str(key): float(value) for key, value in values.items()}
    return canonical_sha256(payload)


def _validate_feature_frame(frame: pd.DataFrame, columns: tuple[str, ...], label: str) -> None:
    if tuple(frame.columns) != columns:
        raise ValueError(f"{label} feature columns differ from the fixed, data-independent schema")
    try:
        values = frame.to_numpy(dtype=float)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"{label} features must be numeric or missing") from error
    if np.isinf(values).any():
        raise ValueError(f"{label} features must not contain infinity")


def validate_fit_partition(partition: Partition) -> Partition:
    """Reject non-fit, misaligned or source-ambiguous data before any estimator is fit."""
    if partition.role != "fit":
        raise ValueError("R3b kNN CV accepts fit rows only")
    if tuple(partition.features.columns) != FIXED_FEATURE_COLUMNS:
        raise ValueError("partition does not use the fixed generic + parser ELEMENTS schema")
    if not partition.features.index.is_unique or not partition.targets.index.is_unique:
        raise ValueError("fit row identities must be unique")
    ids = list(partition.sources.index)
    if not ids or not partition.features.index.equals(partition.sources.index):
        raise ValueError("fit feature/source row identities do not align")
    if not partition.targets.index.equals(partition.sources.index):
        raise ValueError("fit targets/source row identities do not align")
    required = {"source_row_id", "group_id", "paper_id", "source_sha256"}
    if not required <= set(partition.sources.columns):
        raise ValueError("fit partition is missing paper/PDF source identities")
    if partition.sources["source_row_id"].tolist() != ids:
        raise ValueError("fit source_row_id column does not match its index")
    for field in required:
        values = partition.sources[field]
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError(f"fit source identity {field} must be nonempty text")
    for value in partition.sources["source_sha256"]:
        if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
            raise ValueError("fit source PDF identity must be a lowercase SHA256")
    if partition.sources.groupby("paper_id")["group_id"].nunique().gt(1).any():
        raise ValueError("one paper_id cannot span multiple source groups")
    if partition.sources.groupby("source_sha256")["group_id"].nunique().gt(1).any():
        raise ValueError("one PDF SHA cannot span multiple source groups")
    if partition.sources.groupby("group_id")["paper_id"].nunique().lt(1).any():
        raise ValueError("each source group must contain a paper identity")
    _validate_feature_frame(partition.features, FIXED_FEATURE_COLUMNS, "fit")
    try:
        targets = partition.targets.to_numpy(dtype=float)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("fit targets must be finite numeric values") from error
    if not np.isfinite(targets).all():
        raise ValueError("fit targets must be finite numeric values")
    if partition.weights is None or not partition.weights.index.equals(partition.sources.index):
        raise ValueError("fit confidence weights must align with fit source identities")
    weights = partition.weights.to_numpy(dtype=float)
    if (
        not np.isfinite(weights).all()
        or (weights < 0).any()
        or (weights > 1).any()
        or weights.sum() <= 0
    ):
        raise ValueError("fit confidence weights must be finite, in [0, 1], and have positive sum")
    return partition


def _metrics(targets: np.ndarray, predictions: np.ndarray) -> dict[str, float | None]:
    if targets.ndim != 1 or predictions.shape != targets.shape:
        raise ValueError("targets and predictions must be aligned one-dimensional arrays")
    if not np.isfinite(targets).all() or not np.isfinite(predictions).all():
        raise ValueError("metrics require finite targets and predictions")
    return {
        "mae": float(mean_absolute_error(targets, predictions)),
        "rmse": float(math.sqrt(mean_squared_error(targets, predictions))),
        "r2": float(r2_score(targets, predictions)) if len(targets) > 1 else None,
    }


def _estimator(name: str, seed: int) -> Any:
    if name == "mean_baseline":
        return DummyRegressor(strategy="mean")
    if name == "ridge":
        return Ridge(alpha=1.0)
    if name == "random_forest":
        return RandomForestRegressor(
            n_estimators=300,
            min_samples_leaf=2,
            random_state=seed,
            n_jobs=1,
        )
    if name == "hist_gradient_boosting":
        return HistGradientBoostingRegressor(
            max_iter=300,
            max_depth=4,
            learning_rate=0.05,
            random_state=seed,
        )
    if name == "knn":
        return KNeighborsRegressor(
            n_neighbors=KNN_NEIGHBORS,
            weights="uniform",
            metric="minkowski",
            p=2,
            n_jobs=1,
        )
    raise ValueError(f"unknown R3b candidate model: {name}")


def _fold_metrics_row(
    model: str, fold: int, targets: np.ndarray, predictions: np.ndarray, rows: int, groups: int
) -> dict[str, Any]:
    return {
        "model": model,
        "fold": fold,
        "rows": rows,
        "groups": groups,
        **_metrics(targets, predictions),
    }


def run_fit_cv(partition: Partition, *, property_name: str) -> dict[str, Any]:
    """Run fixed five-fold source-group CV over fit rows only; never select a model."""
    partition = validate_fit_partition(partition)
    if not isinstance(property_name, str) or not property_name.strip():
        raise ValueError("property_name must be nonempty")
    group_values = partition.sources["group_id"].to_numpy()
    group_count = int(partition.sources["group_id"].nunique())
    if group_count < N_SPLITS:
        raise ValueError(f"fit-only CV requires at least {N_SPLITS} source groups")
    splits = list(
        GroupKFold(n_splits=N_SPLITS).split(partition.features, partition.targets, group_values)
    )
    fold_for_row = np.full(len(partition.features), -1, dtype=int)
    for fold_index, (train_index, validation_index) in enumerate(splits, start=1):
        if set(group_values[train_index]) & set(group_values[validation_index]):
            raise ValueError("paper/PDF source group overlaps across a CV fold")
        if (fold_for_row[validation_index] != -1).any():
            raise ValueError("a fit row was assigned to more than one validation fold")
        fold_for_row[validation_index] = fold_index
    if (fold_for_row < 1).any():
        raise ValueError("every fit row must receive exactly one OOF prediction")

    names = tuple(row["name"] for row in CANDIDATE_CONFIG)
    oof: dict[str, list[dict[str, Any]]] = {name: [] for name in names}
    fold_metrics: list[dict[str, Any]] = []
    group_metrics: list[dict[str, Any]] = []
    preprocessing: list[dict[str, Any]] = []
    weights = partition.weights.to_numpy(dtype=float)
    row_ids = partition.sources["source_row_id"].tolist()
    groups_series = partition.sources["group_id"]
    sources = partition.sources

    for fold, (train_index, validation_index) in enumerate(splits, start=1):
        train_x = partition.features.iloc[train_index]
        validation_x = partition.features.iloc[validation_index]
        preprocessor = FoldPreprocessor.fit(train_x, FIXED_FEATURE_COLUMNS)
        train_imputed = preprocessor.transform(train_x, scale=False)
        validation_imputed = preprocessor.transform(validation_x, scale=False)
        train_scaled = preprocessor.transform(train_x, scale=True)
        validation_scaled = preprocessor.transform(validation_x, scale=True)
        preprocessing.append(preprocessor.audit_record(fold))
        y_train = partition.targets.iloc[train_index].to_numpy(dtype=float)
        y_validation = partition.targets.iloc[validation_index].to_numpy(dtype=float)
        train_weights = weights[train_index]
        validation_groups = sources.iloc[validation_index]["group_id"]
        if set(validation_groups) != set(groups_series.iloc[validation_index].unique()):
            raise ValueError("validation source group accounting is inconsistent")
        fold_assignments = {int(index): fold for index in validation_index}
        if any(fold_for_row[index] != assigned for index, assigned in fold_assignments.items()):
            raise ValueError("fold assignment changed during evaluation")

        for name in names:
            estimator = _estimator(name, PROTOCOL_SEED)
            if name == "knn":
                if len(train_index) < KNN_NEIGHBORS:
                    raise ValueError("fit fold has fewer rows than the fixed kNN neighbor count")
                estimator.fit(train_scaled, y_train)
                prediction = np.asarray(estimator.predict(validation_scaled), dtype=float)
            else:
                matrix_train = train_scaled if name == "ridge" else train_imputed
                matrix_validation = validation_scaled if name == "ridge" else validation_imputed
                estimator.fit(matrix_train, y_train, sample_weight=train_weights)
                prediction = np.asarray(estimator.predict(matrix_validation), dtype=float)
            if prediction.shape != y_validation.shape or not np.isfinite(prediction).all():
                raise ValueError(f"{name} returned invalid predictions in fold {fold}")
            fold_metrics.append(
                _fold_metrics_row(
                    name,
                    fold,
                    y_validation,
                    prediction,
                    len(validation_index),
                    int(validation_groups.nunique()),
                )
            )
            for local_position, row_position in enumerate(validation_index):
                source = sources.iloc[row_position]
                oof[name].append(
                    {
                        "source_row_id": row_ids[row_position],
                        "group_id": source["group_id"],
                        "paper_id": source["paper_id"],
                        "fold": fold,
                        "target": float(y_validation[local_position]),
                        "prediction": float(prediction[local_position]),
                        "absolute_error": float(
                            abs(y_validation[local_position] - prediction[local_position])
                        ),
                    }
                )
            validation_frame = pd.DataFrame(
                {
                    "group_id": validation_groups.to_numpy(),
                    "target": y_validation,
                    "prediction": prediction,
                }
            )
            for group_id, group_frame in validation_frame.groupby("group_id", sort=True):
                group_metric = _metrics(
                    group_frame["target"].to_numpy(dtype=float),
                    group_frame["prediction"].to_numpy(dtype=float),
                )
                group_metrics.append(
                    {
                        "model": name,
                        "group_id": str(group_id),
                        "fold": fold,
                        "rows": len(group_frame),
                        **group_metric,
                    }
                )

    summaries = {}
    for name in names:
        rows = sorted(oof[name], key=lambda row: row["source_row_id"])
        oof[name] = rows
        target = np.asarray([row["target"] for row in rows], dtype=float)
        prediction = np.asarray([row["prediction"] for row in rows], dtype=float)
        summaries[name] = {"rows": len(rows), "groups": group_count, **_metrics(target, prediction)}
    return {
        "property": property_name,
        "seed": PROTOCOL_SEED,
        "folds": N_SPLITS,
        "rows": len(partition.features),
        "groups": group_count,
        "candidate_config": [dict(row) for row in CANDIDATE_CONFIG],
        "preprocessing": preprocessing,
        "summary": summaries,
        "fit_oof_predictions": oof,
        "fit_fold_metrics": fold_metrics,
        "fit_group_metrics": group_metrics,
    }


def predeclared_config(property_name: str) -> dict[str, Any]:
    """Serializable fixed analysis contract emitted before any real candidate run."""
    if property_name not in {"specific_capacity", "capacity_retention"}:
        raise ValueError("unsupported R3b property")
    return {
        "property": property_name,
        "protocol_seed": PROTOCOL_SEED,
        "splitter": {"type": "GroupKFold", "n_splits": N_SPLITS, "group": "protocol group_id"},
        "feature_schema": {
            "type": "data_independent_generic_plus_parser_elements",
            "columns": list(FIXED_FEATURE_COLUMNS),
            "element_symbols_sha256": canonical_sha256(sorted(ELEMENTS)),
        },
        "preprocessing": {
            "imputation": "per outer-fold training median; zero for all-missing train columns",
            "standardization": "per outer-fold training mean and population standard deviation; zero scale becomes one; Ridge and kNN only",
        },
        "candidate_config": [dict(row) for row in CANDIDATE_CONFIG],
        "weighting_policy": {
            "mean_baseline_ridge_random_forest_hist_gradient_boosting": "existing fit confidence sample_weight",
            "knn": "unweighted; sklearn KNeighborsRegressor.fit does not accept sample_weight",
            "metrics": "unweighted MAE, RMSE and R2",
            "comparison_caveat": "kNN and other estimators have different training-weight policies; do not claim identical training objectives",
        },
        "model_selection": "none; all parameters fixed before run",
        "roles_used": ["fit"],
        "roles_excluded": ["calibration", "test", "excluded_gold_and_pdf_aliases"],
        "outputs": [
            "fit_oof_predictions.jsonl",
            "fit_fold_metrics.jsonl",
            "fit_group_metrics.jsonl",
            "fit_preprocessing_audit.json",
        ],
        "interpretation": "retrospective candidate OOF on previously analyzed extracted values; not a new blind test or quality certification",
    }
