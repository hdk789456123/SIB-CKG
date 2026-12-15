"""Reproducible tree-SHAP explanations, with an explicit non-SHAP fallback."""

from __future__ import annotations

import json
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance


def _tree_explanation(model: Any, X: pd.DataFrame):
    import shap

    # Preserve NaNs: the fitted HistGradientBoosting model learns missing-value routes.
    # Filling them only for SHAP would explain different predictions from the model's.
    explanation = shap.TreeExplainer(model)(X)
    values = np.asarray(explanation.values)
    if values.shape != X.shape:
        raise ValueError(f"expected scalar-regression SHAP values {X.shape}, got {values.shape}")
    reconstructed = np.asarray(explanation.base_values).reshape(-1) + values.sum(axis=1)
    if not np.allclose(reconstructed, model.predict(X), rtol=1e-4, atol=1e-8):
        raise ValueError("SHAP contributions do not reconstruct the fitted model predictions")
    return shap, explanation


def _permutation_frame(model: Any, X: pd.DataFrame, y: pd.Series, seed: int) -> pd.DataFrame:
    result = permutation_importance(model, X, y, n_repeats=10, random_state=seed)
    frame = pd.DataFrame({"importance": result.importances_mean,
                          "importance_std": result.importances_std}, index=X.columns)
    frame["method"] = "permutation"
    return frame.sort_values("importance", ascending=False)


def _shap_frame(explanation, columns) -> pd.DataFrame:
    scores = pd.Series(np.abs(explanation.values).mean(axis=0), index=columns)
    frame = scores.sort_values(ascending=False).rename("importance").to_frame()
    frame["method"] = "mean|SHAP|"
    return frame


def global_importance(model: Any, X: pd.DataFrame, y: pd.Series, *, seed: int = 0) -> pd.DataFrame:
    """Compatibility API for callers that only need the importance table."""
    try:
        _, explanation = _tree_explanation(model, X)
        return _shap_frame(explanation, X.columns)
    except Exception:  # noqa: BLE001 - optional SHAP/model support; explicitly label fallback
        return _permutation_frame(model, X, y, seed)


def explain_model(
    model: Any, X: pd.DataFrame, y: pd.Series, out_dir: Path, *,
    sample_metadata: pd.DataFrame | None = None, seed: int = 0,
    max_samples: int = 200, max_display: int = 15,
) -> dict[str, Any]:
    """Write four actual SHAP plot types plus the exact sample/attribution tables.

    Explanations describe the final fitted model on a deterministic sample of training
    rows. They are not held-out predictions or causal effects. Unsupported models or
    missing SHAP produce only a labelled permutation-importance plot, never fake SHAP.
    """
    if len(X) < 2 or X.shape[1] == 0 or len(X) != len(y) or max_samples < 2:
        raise ValueError("explanations require aligned nonempty X/y and max_samples >= 2")
    if sample_metadata is not None and len(sample_metadata) != len(X):
        raise ValueError("explanation metadata must align one-to-one with training rows")
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_dir.mkdir(parents=True, exist_ok=True)
    figure_dir = out_dir / "figures"
    figure_dir.mkdir(exist_ok=True)
    for name in ("shap_global_bar.png", "shap_beeswarm.png", "shap_dependence.png",
                 "shap_local_waterfall.png", "permutation_importance.png"):
        (figure_dir / name).unlink(missing_ok=True)
    (out_dir / "shap_values.csv").unlink(missing_ok=True)
    positions = np.sort(np.random.default_rng(seed).choice(len(X), min(max_samples, len(X)), replace=False))
    sample = X.iloc[positions].copy()
    target = y.iloc[positions]
    predictions = np.asarray(model.predict(sample))
    provenance = (sample_metadata.iloc[positions].reset_index(drop=True).copy()
                  if sample_metadata is not None else pd.DataFrame(index=range(len(sample))))
    provenance.insert(0, "training_row_position", positions)
    provenance["target"] = target.to_numpy()
    provenance["prediction"] = predictions
    for column in sample.columns:
        provenance[f"feature:{column}"] = sample[column].to_numpy()
    provenance.to_csv(out_dir / "explanation_samples.csv", index=False)
    summary: dict[str, Any] = {
        "method": "shap.TreeExplainer", "model_class": type(model).__name__, "seed": seed,
        "population_rows": len(X), "sample_rows": len(sample),
        "sample_positions": positions.tolist(), "features": list(X.columns),
        "feature_source": "backend.infrastructure.ml.features.featurize",
        "sample_source": "explanation_samples.csv (positions refer to modelling_table.csv)",
        "scope": "final fitted model on training sample; not held-out performance or causal evidence",
        "figures": [], "plot_errors": {}, "shap_figure_target": 4,
    }
    try:
        summary["shap_version"] = version("shap")
    except PackageNotFoundError:
        summary["shap_version"] = None

    def render(name: str, draw) -> None:
        before = set(plt.get_fignums())
        state = np.random.get_state()
        try:
            np.random.seed(seed)  # SHAP uses NumPy's global RNG for beeswarm/scatter jitter.
            draw()
            figure = plt.gcf()
            path = figure_dir / name
            figure.savefig(path, dpi=180, bbox_inches="tight", metadata={"Software": "SIB-CKG"})
            summary["figures"].append(str(path))
        except Exception as error:  # noqa: BLE001 - record actual plotting failures, no placeholders
            summary["plot_errors"][name] = f"{type(error).__name__}: {error}"
        finally:
            np.random.set_state(state)
            for figure_id in set(plt.get_fignums()) - before:
                plt.close(figure_id)

    try:
        shap, explanation = _tree_explanation(model, sample)
    except Exception as error:  # noqa: BLE001 - missing SHAP or unsupported estimator
        summary["method"] = "permutation"
        summary["fallback_reason"] = f"{type(error).__name__}: {error}"
        importance = _permutation_frame(model, sample, target, seed)

        def permutation_plot():
            selected = importance.head(max_display).iloc[::-1]
            _, axis = plt.subplots(figsize=(7, max(3, len(selected) * 0.32)))
            axis.barh(selected.index, selected["importance"], xerr=selected["importance_std"])
            axis.set_xlabel("Decrease in R² after permutation")
            axis.set_title("Permutation importance (non-SHAP fallback)")

        render("permutation_importance.png", permutation_plot)
    else:
        importance = _shap_frame(explanation, sample.columns)
        shap_values = pd.DataFrame(explanation.values, columns=sample.columns)
        shap_values.insert(0, "training_row_position", positions)
        shap_values.insert(1, "base_value", np.broadcast_to(np.asarray(explanation.base_values).reshape(-1), len(sample)))
        shap_values.insert(2, "model_prediction", predictions)
        shap_values.to_csv(out_dir / "shap_values.csv", index=False)
        summary["attribution_source"] = "shap_values.csv"
        summary["additivity_checked"] = True
        if not np.any(np.asarray(explanation.values) != 0):
            summary["omitted_reason"] = "all SHAP contributions are zero; uninformative plots omitted"
        else:
            plot_features = [str(column) for index, column in enumerate(sample.columns)
                             if np.any(np.asarray(explanation.values)[:, index] != 0)]
            plotted = explanation[:, plot_features]
            summary["plot_features"] = plot_features
            summary["zero_attribution_features_omitted"] = [str(c) for c in sample.columns if c not in plot_features]
            display = min(max_display, len(plot_features))
            feature = str(importance.index[0])
            # A typical case, not a hand-picked large effect or high-error example.
            local = int(np.argmin(np.abs(predictions - np.median(predictions))))
            summary["dependence_feature"] = feature
            summary["local_sample"] = {
                "selection_rule": "prediction nearest median of explanation sample; first row breaks ties",
                "training_row_position": int(positions[local]),
                "prediction": float(predictions[local]),
                "base_value": float(np.asarray(explanation.base_values).reshape(-1)[local]),
                "paper_id": str(provenance.iloc[local]["paper_id"]) if "paper_id" in provenance else None,
            }
            render("shap_global_bar.png", lambda: shap.plots.bar(plotted, max_display=display, show=False))
            render("shap_beeswarm.png", lambda: shap.plots.beeswarm(plotted, max_display=display, show=False))
            render("shap_dependence.png", lambda: shap.plots.scatter(plotted[:, feature], show=False))
            render("shap_local_waterfall.png", lambda: shap.plots.waterfall(plotted[local], max_display=display, show=False))
    importance.to_csv(out_dir / "importance.csv", index_label="feature")
    summary["figure_count"] = len(summary["figures"])
    summary["shap_four_figures_complete"] = summary["method"] == "shap.TreeExplainer" and summary["figure_count"] == 4
    (out_dir / "explanation_metadata.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return summary
