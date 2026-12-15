from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backend.infrastructure.ingestion.llm_extraction.schemas import MeasurementRecord
from backend.infrastructure.ml import train
from backend.infrastructure.ml.dataset import build_table
from backend.infrastructure.ml.train import (
    cross_validate,
    select_ridge_alpha,
    validate_quantile_intervals,
)


def _rec(paper: str, formula: str, value: float, **kw: object) -> MeasurementRecord:
    return MeasurementRecord.model_validate(
        {
            "paper_id": paper,
            "material_mention": formula,
            "formula": formula,
            "property": "specific_capacity",
            "value": value,
            "unit": "mAh/g",
            **kw,
        }
    )


def test_weights_track_grounding_status() -> None:
    records = [
        _rec("P1", "Na0.67Ni0.33Mn0.67O2", 120.0, grounding_status="pass", grounding_similarity=1.0),
        _rec("P2", "Na3V2(PO4)3", 110.0, grounding_status="partial", grounding_similarity=0.6),
        _rec("P3", "Na3V2(PO4)3", 105.0),
    ]
    table = build_table(records, [], property_name="specific_capacity", require_grounded=False)
    assert len(table.weights) == len(table.y)
    assert table.weights.iloc[0] == pytest.approx(1.0)
    assert table.weights.iloc[1] == pytest.approx(0.5)
    assert table.weights.iloc[2] == pytest.approx(1.0)


def test_cross_validate_accepts_weights() -> None:
    frame = pd.DataFrame({"a": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0], "b": [2.0, 1.0, 3.0, 2.0, 1.0, 4.0]})
    target = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    groups = pd.Series(["P1", "P1", "P2", "P2", "P3", "P3"])
    result = cross_validate(frame, target, groups, weights=pd.Series([1.0] * 6))
    assert "mean_baseline" in result
    assert result["mean_baseline"]["folds"] == 3


def test_interval_validation_holds_out_whole_papers_and_reports_raw_crossings(monkeypatch) -> None:
    frame = pd.DataFrame({"marker": range(12), "condition": [float("nan"), 2.0, 8.0, 10.0] * 3})
    target = pd.Series([6.0] * 12)
    groups = pd.Series([f"P{i // 4}" for i in range(12)])
    weights = pd.Series(np.linspace(0.5, 1.0, 12))
    fits = []

    def fit(X, y, *, seed=0, weights=None):
        assert seed == 7 and weights is not None
        np.testing.assert_allclose(weights, globals_weights.iloc[X.index])
        assert set(X.index) == set(y.index)
        train_papers = set(groups.iloc[X.index])
        medians = X.median(numeric_only=True)
        fits.append(set(X.index))

        class HeldOutOnly:
            def __init__(self, value):
                self.value = value

            def predict(self, held_out):
                assert not train_papers & set(groups.iloc[held_out.index])
                assert not set(X.index) & set(held_out.index)
                expected = frame.iloc[held_out.index].fillna(medians).fillna(0.0)
                pd.testing.assert_frame_equal(held_out, expected)
                return np.full(len(held_out), self.value)

        return {"models": {"p10": HeldOutOnly(10.0), "p50": HeldOutOnly(6.0), "p90": HeldOutOnly(2.0)},
                "medians": medians, "columns": list(X.columns)}

    globals_weights = weights
    monkeypatch.setattr(train, "fit_quantile_models", fit)
    metrics, oof, papers = validate_quantile_intervals(frame, target, groups, n_splits=3, seed=7, weights=weights)
    assert len(fits) == 3 and all(len(indices) == 8 for indices in fits)
    assert metrics["all_rows_predicted_once"] and metrics["train_test_papers_disjoint"]
    assert oof["training_row_position"].tolist() == list(range(12))
    assert oof.groupby("paper_id")["fold"].nunique().eq(1).all()
    assert metrics["summary"]["raw_lower_above_upper_fraction"] == 1.0
    assert metrics["summary"]["bounds_adjusted_fraction"] == 1.0
    assert metrics["summary"]["raw_coverage"] == 0.0
    assert metrics["summary"]["coverage"] == metrics["summary"]["paper_balanced_coverage"] == 1.0
    assert metrics["summary"]["mean_width"] == metrics["summary"]["median_width"] == 0.0
    assert len(papers) == 3 and papers["rows"].eq(4).all()


def test_ridge_alpha_selection_keeps_inner_papers_preprocessing_and_weights_separate(monkeypatch) -> None:
    frame = pd.DataFrame({"x": [0.0, np.nan, 4.0, 8.0, np.nan, 100.0]})
    target = pd.Series([0.0, 1.0, 3.0, 7.0, 10.0, 20.0])
    groups = pd.Series(["P1", "P1", "P2", "P2", "P3", "P3"])
    weights = pd.Series([0.3, 0.5, 0.6, 0.7, 0.9, 1.0])
    original_fit, original_predict, original_mae = train._fit, train._predict, train.mean_absolute_error
    fits, losses = [], []

    def fit(model, X, y, sample_weights):
        np.testing.assert_allclose(sample_weights, weights.iloc[X.index])
        fits.append(set(X.index))
        return original_fit(model, X, y, sample_weights)

    def predict(model, X, train_medians):
        assert not set(X.index) & fits[-1]
        assert not set(groups.iloc[X.index]) & set(groups.iloc[sorted(fits[-1])])
        pd.testing.assert_series_equal(train_medians, frame.iloc[sorted(fits[-1])].median(numeric_only=True))
        return original_predict(model, X, train_medians)

    def mae(y, prediction, *, sample_weight):
        np.testing.assert_allclose(sample_weight, weights.iloc[y.index])
        losses.append(len(y))
        return original_mae(y, prediction, sample_weight=sample_weight)

    monkeypatch.setattr(train, "_fit", fit)
    monkeypatch.setattr(train, "_predict", predict)
    monkeypatch.setattr(train, "mean_absolute_error", mae)
    alpha, metadata = select_ridge_alpha(frame, target, groups, weights=weights, alphas=(0.1, 10.0))
    assert alpha in (0.1, 10.0) and len(fits) == len(losses) == 6
    assert metadata["metric"] == "weighted MAE"
    assert all(not set(fold["train_papers"]) & set(fold["test_papers"]) for fold in metadata["folds"])
