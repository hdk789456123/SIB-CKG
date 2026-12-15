"""Model comparison with paper-grouped cross-validation (plan v2, R3b / ADR-13).

Random splits leak: several measurements from one paper share material and conditions, so
they must never be split between train and test. ``GroupKFold`` over ``paper_id`` is used
throughout. Gradient boosting is sklearn's histogram implementation by default (see ``gradient_boosting``).
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def gradient_boosting(seed: int = 0) -> Any:
    """sklearn histogram boosting by default; XGBoost only when ``USE_XGBOOST=1``.

    xgboost and torch each ship an OpenMP runtime on macOS and crash when both are loaded in
    one process (the retrieval stack imports torch), so xgboost is opt-in for standalone
    training runs. Both are NaN-aware and give comparable results on tabular data.
    """
    if os.environ.get("USE_XGBOOST") == "1":
        from xgboost import XGBRegressor

        return XGBRegressor(n_estimators=300, max_depth=4, learning_rate=0.05, subsample=0.8, random_state=seed)
    return HistGradientBoostingRegressor(max_iter=300, max_depth=4, learning_rate=0.05, random_state=seed)


def candidate_models(seed: int = 0) -> dict[str, Any]:
    return {
        "mean_baseline": DummyRegressor(strategy="mean"),
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "random_forest": RandomForestRegressor(n_estimators=300, min_samples_leaf=2, random_state=seed, n_jobs=-1),
        "gradient_boosting": gradient_boosting(seed),
    }


def _needs_impute(model: Any) -> bool:
    """Models without native NaN support (everything except boosting) need imputed input."""
    if hasattr(model, "steps"):  # pipeline (ridge)
        return True
    return isinstance(model, RandomForestRegressor | DummyRegressor)


def _fit(model: Any, X: pd.DataFrame, y: pd.Series, weights: pd.Series | None = None) -> Any:
    from sklearn.base import clone

    fitted = clone(model)
    data = X.fillna(X.median(numeric_only=True)).fillna(0.0) if _needs_impute(fitted) else X
    if weights is None:
        return fitted.fit(data, y)
    if hasattr(fitted, "steps"):  # pipeline: sample_weight must be routed to the last step
        return fitted.fit(data, y, **{f"{fitted.steps[-1][0]}__sample_weight": weights})
    return fitted.fit(data, y, sample_weight=weights)


def _predict(model: Any, X: pd.DataFrame, train_medians: pd.Series) -> np.ndarray:
    return model.predict(X.fillna(train_medians).fillna(0.0) if _needs_impute(model) else X)


def select_ridge_alpha(
    X: pd.DataFrame, y: pd.Series, groups: pd.Series, *, weights: pd.Series | None = None,
    alphas: tuple[float, ...] | None = None, n_splits: int = 3,
) -> tuple[float, dict[str, Any]]:
    """Bounded inner paper CV; imputation/scaling are fit on each inner train fold."""
    candidates = tuple(np.logspace(-2, 3, 12)) if alphas is None else alphas
    if groups.nunique() < 2:
        return 1.0, {"selected_alpha": 1.0, "folds": [], "reason": "one training paper; fixed alpha"}
    splits = min(n_splits, groups.nunique())
    partitions = list(GroupKFold(n_splits=splits).split(X, y, groups))
    scores = []
    for alpha in candidates:
        losses = []
        for train, test in partitions:
            model = make_pipeline(StandardScaler(), Ridge(alpha=float(alpha)))
            fitted = _fit(model, X.iloc[train], y.iloc[train], None if weights is None else weights.iloc[train])
            prediction = _predict(fitted, X.iloc[test], X.iloc[train].median(numeric_only=True))
            losses.append(mean_absolute_error(
                y.iloc[test], prediction, sample_weight=None if weights is None else weights.iloc[test],
            ))
        scores.append({"alpha": float(alpha), "mae_mean": float(np.mean(losses))})
    selected = min(scores, key=lambda row: row["mae_mean"])["alpha"]
    return selected, {
        "selected_alpha": selected, "metric": "weighted MAE" if weights is not None else "MAE",
        "candidates": scores,
        "folds": [{"fold": fold + 1,
                   "train_papers": sorted(groups.iloc[train].unique()),
                   "test_papers": sorted(groups.iloc[test].unique())}
                  for fold, (train, test) in enumerate(partitions)],
    }


def cross_validate(
    X: pd.DataFrame,
    y: pd.Series,
    groups: pd.Series,
    *,
    n_splits: int = 5,
    seed: int = 0,
    weights: pd.Series | None = None,
) -> dict[str, dict[str, Any]]:
    n_groups = groups.nunique()
    splits = max(2, min(n_splits, n_groups))
    results: dict[str, dict[str, Any]] = {}
    for name, model in candidate_models(seed).items():
        maes, r2s = [], []
        alpha_selection = []
        for fold, (train_index, test_index) in enumerate(GroupKFold(n_splits=splits).split(X, y, groups)):
            X_train, X_test = X.iloc[train_index], X.iloc[test_index]
            train_weights = None if weights is None else weights.iloc[train_index]
            if name == "ridge":
                alpha, selection = select_ridge_alpha(
                    X_train, y.iloc[train_index], groups.iloc[train_index], weights=train_weights,
                )
                model.set_params(ridge__alpha=alpha)
                alpha_selection.append({"outer_fold": fold + 1, **selection})
            fitted = _fit(model, X_train, y.iloc[train_index], train_weights)
            prediction = _predict(fitted, X_test, X_train.median(numeric_only=True))
            maes.append(mean_absolute_error(y.iloc[test_index], prediction))
            r2s.append(r2_score(y.iloc[test_index], prediction) if len(test_index) > 1 else float("nan"))
        results[name] = {
            "mae_mean": float(np.nanmean(maes)),
            "mae_std": float(np.nanstd(maes)),
            "r2_mean": float(np.nanmean(r2s)),
            "r2_std": float(np.nanstd(r2s)),
            "folds": splits,
        }
        if alpha_selection:
            results[name]["alpha_selection"] = alpha_selection
    return results


def fit_quantile_models(
    X: pd.DataFrame, y: pd.Series, *, seed: int = 0, weights: pd.Series | None = None,
) -> dict[str, Any]:
    """Median + 10% / 90% quantile models; nominal bounds are not calibrated guarantees."""
    filled = X.fillna(X.median(numeric_only=True)).fillna(0.0)
    models = {
        label: GradientBoostingRegressor(loss="quantile", alpha=alpha, n_estimators=200, max_depth=3, random_state=seed)
        for label, alpha in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9))
    }
    for model in models.values():
        model.fit(filled, y, sample_weight=weights)
    return {"models": models, "medians": X.median(numeric_only=True), "columns": list(X.columns)}


def _interval_metrics(rows: pd.DataFrame) -> dict[str, float | int]:
    return {
        "rows": len(rows), "papers": int(rows["paper_id"].nunique()),
        "coverage": float(rows["covered"].mean()),
        "paper_balanced_coverage": float(rows.groupby("paper_id")["covered"].mean().mean()),
        "mean_width": float(rows["width"].mean()), "median_width": float(rows["width"].median()),
        "paper_balanced_mean_width": float(rows.groupby("paper_id")["width"].mean().mean()),
        "raw_coverage": float(rows["raw_covered"].mean()),
        "raw_lower_above_upper_count": int(rows["raw_crossed"].sum()),
        "raw_lower_above_upper_fraction": float(rows["raw_crossed"].mean()),
        "raw_median_outside_bounds_fraction": float(rows["raw_median_outside_bounds"].mean()),
        "bounds_adjusted_fraction": float(rows["bounds_adjusted"].mean()),
    }


def validate_quantile_intervals(
    X: pd.DataFrame, y: pd.Series, groups: pd.Series, *, n_splits: int = 5, seed: int = 0,
    weights: pd.Series | None = None,
) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """Evaluate only out-of-fold papers, using the deployed predictor's median clamp.

    Independent quantile fits can cross. Save all raw predictions and disclose both raw
    coverage/crossings and effective bounds min(p10,p50), max(p90,p50). This is empirical
    held-out validation, not conformal calibration or a guaranteed 80% prediction region.
    """
    if groups.nunique() < 2:
        raise ValueError("interval validation needs at least two papers")
    splits = min(n_splits, groups.nunique())
    held_out, fold_metadata = [], []
    for fold, (train, test) in enumerate(GroupKFold(n_splits=splits).split(X, y, groups), start=1):
        bundle = fit_quantile_models(
            X.iloc[train], y.iloc[train], seed=seed, weights=None if weights is None else weights.iloc[train],
        )
        features = X.iloc[test].reindex(columns=bundle["columns"]).fillna(bundle["medians"]).fillna(0.0)
        predictions = {name: model.predict(features) for name, model in bundle["models"].items()}
        rows = pd.DataFrame({
            "training_row_position": test, "paper_id": groups.iloc[test].to_numpy(), "fold": fold,
            "target": y.iloc[test].to_numpy(),
            "sample_weight": 1.0 if weights is None else weights.iloc[test].to_numpy(), **predictions,
        })
        rows["low"] = np.minimum(rows["p10"], rows["p50"])
        rows["high"] = np.maximum(rows["p90"], rows["p50"])
        rows["width"] = rows["high"] - rows["low"]
        rows["raw_crossed"] = rows["p10"] > rows["p90"]
        rows["raw_median_outside_bounds"] = (rows["p50"] < rows["p10"]) | (rows["p50"] > rows["p90"])
        rows["bounds_adjusted"] = (rows["low"] != rows["p10"]) | (rows["high"] != rows["p90"])
        rows["raw_covered"] = (rows["target"] >= rows["p10"]) & (rows["target"] <= rows["p90"])
        rows["covered"] = (rows["target"] >= rows["low"]) & (rows["target"] <= rows["high"])
        held_out.append(rows)
        fold_metadata.append({"fold": fold, "train_rows": len(train),
                              "train_papers": sorted(groups.iloc[train].unique()),
                              "test_papers": sorted(groups.iloc[test].unique()), **_interval_metrics(rows)})
    oof = pd.concat(held_out, ignore_index=True).sort_values("training_row_position").reset_index(drop=True)
    per_paper = oof.groupby(["paper_id", "fold"], as_index=False).agg(
        rows=("covered", "size"), coverage=("covered", "mean"), mean_width=("width", "mean"),
        median_width=("width", "median"), raw_coverage=("raw_covered", "mean"),
        raw_lower_above_upper_fraction=("raw_crossed", "mean"),
    )
    return {
        "method": "paper-held-out GroupKFold quantile regression", "nominal_coverage": 0.8,
        "quantiles": [0.1, 0.5, 0.9],
        "bound_correction": "low=min(p10,p50); high=max(p90,p50), identical to PropertyPredictor",
        "interpretation": "empirical out-of-paper coverage of uncalibrated nominal quantile bounds; no 80% guarantee",
        "metrics_weighting": "unweighted held-out rows; paper-balanced coverage also reported",
        "train_test_papers_disjoint": all(
            not set(fold["train_papers"]) & set(fold["test_papers"]) for fold in fold_metadata
        ),
        "all_rows_predicted_once": bool(oof["training_row_position"].tolist() == list(range(len(X)))),
        "summary": _interval_metrics(oof), "folds": fold_metadata,
    }, oof, per_paper
