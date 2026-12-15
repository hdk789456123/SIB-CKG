from __future__ import annotations

import pickle

import numpy as np
import pandas as pd
import pytest

from backend.infrastructure.ml import calibrated_experiment as experiment
from backend.infrastructure.ml.calibrated_experiment import (
    Partition,
    calibrate_quantiles,
    evaluate_test,
    fit_quantiles,
    model_metadata,
    partition_from_rows,
)

COLUMNS = ["feature:el_Na", "feature:c_rate", "feature:temperature_C"]


class SpyRegressor:
    fits = []
    predictions = []

    def __init__(self, shift):
        self.shift = shift

    def fit(self, X, y, sample_weight):
        type(self).fits.append((X.copy(), y.copy(), sample_weight.copy()))
        self.mean = float(np.average(y, weights=sample_weight))
        return self

    def predict(self, X):
        type(self).predictions.append(X.copy())
        return np.full(len(X), self.mean + self.shift)


@pytest.fixture
def spy(monkeypatch):
    SpyRegressor.fits = []
    SpyRegressor.predictions = []
    monkeypatch.setattr(experiment, "_fixed_models", lambda seed: {
        "p10": SpyRegressor(-2), "p50": SpyRegressor(0), "p90": SpyRegressor(2),
    })
    return SpyRegressor


def _partition(role, start, groups=20, per_group=2):
    rows = groups * per_group
    index = [f"row:{start + i:05d}" for i in range(rows)]
    features = pd.DataFrame({COLUMNS[0]: [0.2] * rows,
                             COLUMNS[1]: [float("nan"), 2.0] * (rows // 2),
                             COLUMNS[2]: [float("nan")] * rows}, index=index)
    targets = pd.Series(np.arange(rows) + 80.0, index=index)
    sources = pd.DataFrame({"source_row_id": index,
                            "group_id": [f"g{start + i // per_group}" for i in range(rows)],
                            "paper_id": [f"p{start + i // per_group}" for i in range(rows)],
                            "source_sha256": [f"{start + i // per_group:064x}" for i in range(rows)]}, index=index)
    weights = pd.Series(np.linspace(0.5, 1, rows), index=index) if role == "fit" else None
    return Partition(role, features, targets, sources, weights)


def test_fixed_model_family_and_hyperparameters_have_no_search():
    models = experiment._fixed_models(123)
    for name, alpha in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9)):
        params = models[name].get_params()
        assert params["n_estimators"] == 200 and params["max_depth"] == 3
        assert params["learning_rate"] == 0.1 and params["subsample"] == 1
        assert params["loss"] == "quantile" and params["alpha"] == alpha
        assert params["random_state"] == 123


def test_fit_imputation_weights_and_calibration_are_isolated_with_spies(spy, monkeypatch):
    fit, calibration, test = _partition("fit", 0), _partition("calibration", 100), _partition("test", 200)
    test.features[COLUMNS[1]] = 100000.0
    seen_calibration = []
    original = experiment.fit_group_calibration

    def score(target, low, high, groups, **kwargs):
        assert set(target.index) == set(calibration.sources.index)
        assert set(groups) == set(calibration.sources["group_id"])
        assert not set(target.index) & set(test.targets.index)
        seen_calibration.append(tuple(target.index))
        return original(target, low, high, groups, **kwargs)

    monkeypatch.setattr(experiment, "fit_group_calibration", score)
    fitted = fit_quantiles(fit, COLUMNS, seed=9)
    assert len(spy.fits) == 3
    for X, y, weights in spy.fits:
        assert set(X.index) == set(fit.sources.index)
        pd.testing.assert_series_equal(y, fit.targets.sort_index())
        pd.testing.assert_series_equal(weights, fit.weights.sort_index())
        assert X[COLUMNS[1]].eq(2).all() and X[COLUMNS[2]].eq(0).all()
    bundle, cal_evaluation = calibrate_quantiles(fitted, calibration)
    assert len(seen_calibration) == 1 and bundle.calibration.n_groups == 20
    assert len(spy.predictions) == 3
    assert all(set(X.index) == set(calibration.features.index) for X in spy.predictions)
    result = evaluate_test(bundle, test)
    assert len(spy.fits) == 3 and len(seen_calibration) == 1
    assert len(spy.predictions) == 6
    assert set(result.predictions.index) == set(test.sources.index)
    assert set(cal_evaluation.predictions.index) == set(calibration.sources.index)


def test_changing_test_targets_cannot_change_models_or_calibration_offset(spy):
    fit, calibration, test = _partition("fit", 0), _partition("calibration", 100), _partition("test", 200)
    fitted = fit_quantiles(fit, COLUMNS, seed=1)
    bundle, _ = calibrate_quantiles(fitted, calibration)
    frozen = pickle.dumps(bundle)
    before = evaluate_test(bundle, test)
    changed = Partition("test", test.features, test.targets + 1e6, test.sources)
    after = evaluate_test(bundle, changed)
    assert pickle.dumps(bundle) == frozen
    for column in ("p10", "p50", "p90", "effective_low", "effective_high", "calibrated_low", "calibrated_high"):
        pd.testing.assert_series_equal(before.predictions[column], after.predictions[column])
    assert before.summary["calibrated"]["row_coverage"] != after.summary["calibrated"]["row_coverage"]


def test_bundle_roundtrip_preserves_effective_and_calibrated_predictions(spy):
    fitted = fit_quantiles(_partition("fit", 0), COLUMNS, seed=3)
    bundle, _ = calibrate_quantiles(fitted, _partition("calibration", 100))
    restored = pickle.loads(pickle.dumps(bundle))
    first = evaluate_test(bundle, _partition("test", 200))
    second = evaluate_test(restored, _partition("test", 200))
    pd.testing.assert_frame_equal(first.predictions, second.predictions)
    pd.testing.assert_frame_equal(first.group_metrics, second.group_metrics)
    assert first.summary == second.summary


def test_independent_reordering_is_aligned_by_source_row_id(spy):
    partition = _partition("fit", 0)
    reordered = Partition("fit", partition.features.sample(frac=1, random_state=1),
                          partition.targets.sample(frac=1, random_state=2),
                          partition.sources.sample(frac=1, random_state=3),
                          partition.weights.sample(frac=1, random_state=4))
    original = fit_quantiles(partition, COLUMNS, seed=4)
    shuffled = fit_quantiles(reordered, COLUMNS, seed=4)
    assert pickle.dumps(original) == pickle.dumps(shuffled)


def test_source_anchor_join_preserves_alignment_after_modelling_csv_shuffle():
    rows = [{"paper_id": f"P{i}", "training_row_position": str(i), "source_run_dir": "run",
             "target": str(80 + i), "sample_weight": "0.5", **{c: str(i) for c in COLUMNS}} for i in range(4)]
    membership = [{"source_row_id": f"row:{i}", "group_id": f"g{i}", "paper_id": f"P{i}",
                   "source_sha256": f"{i:064x}", "training_row_position": str(i),
                   "source_run_dir": "run", "split": "fit"} for i in range(4)]
    first = partition_from_rows(rows, membership, COLUMNS, "fit")
    second = partition_from_rows(list(reversed(rows)), list(reversed(membership)), COLUMNS, "fit")
    pd.testing.assert_frame_equal(first.features, second.features)
    pd.testing.assert_series_equal(first.targets, second.targets)
    pd.testing.assert_frame_equal(first.sources, second.sources)


def test_raw_crossings_are_preserved_and_effective_bounds_are_label_independent(spy, monkeypatch):
    monkeypatch.setattr(experiment, "_fixed_models", lambda seed: {
        "p10": SpyRegressor(10), "p50": SpyRegressor(6), "p90": SpyRegressor(2),
    })
    fitted = fit_quantiles(_partition("fit", 0), COLUMNS, seed=5)
    bundle, result = calibrate_quantiles(fitted, _partition("calibration", 100))
    assert result.summary["raw_crossed_count"] == len(result.predictions)
    assert result.predictions["p10"].gt(result.predictions["p90"]).all()
    assert result.predictions["effective_low"].eq(result.predictions["p50"]).all()
    assert result.predictions["effective_high"].eq(result.predictions["p50"]).all()
    assert result.predictions["calibrated_low"].le(result.predictions["effective_low"]).all()
    metadata = model_metadata(bundle)
    assert metadata["artifact_status"] == "candidate_only"
    assert not metadata["quality_certified"] and not metadata["gpu_training_authorized"]


@pytest.mark.parametrize("identity", ["source_row_id", "group_id", "paper_id", "source_sha256"])
def test_calibration_and_test_reject_all_source_alias_leakage(spy, identity):
    fit = _partition("fit", 0)
    calibration = _partition("calibration", 100)
    leaked = calibration.sources.copy()
    first_group = leaked["group_id"] == leaked["group_id"].iloc[0]
    leaked.loc[first_group, identity] = fit.sources[identity].iloc[0]
    if identity == "source_row_id":
        with pytest.raises(ValueError, match="identity column"):
            calibrate_quantiles(fit_quantiles(fit, COLUMNS, seed=1),
                                Partition("calibration", calibration.features, calibration.targets, leaked))
    else:
        with pytest.raises(ValueError, match="source leakage"):
            calibrate_quantiles(fit_quantiles(fit, COLUMNS, seed=1),
                                Partition("calibration", calibration.features, calibration.targets, leaked))


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1, 2, True])
def test_invalid_fit_weights_fail_before_any_model_fit(spy, bad):
    fit = _partition("fit", 0)
    object_weights = fit.weights.astype(object)
    object_weights.iloc[0] = bad
    fit = Partition(fit.role, fit.features, fit.targets, fit.sources, object_weights)
    with pytest.raises(ValueError):
        fit_quantiles(fit, COLUMNS, seed=0)
    assert not spy.fits


def test_test_role_cannot_be_passed_to_fit_or_calibration(spy):
    test = _partition("test", 200)
    with pytest.raises(ValueError, match="expected fit"):
        fit_quantiles(test, COLUMNS, seed=0)
    fitted = fit_quantiles(_partition("fit", 0), COLUMNS, seed=0)
    with pytest.raises(ValueError, match="expected calibration"):
        calibrate_quantiles(fitted, test)


def test_one_small_real_cpu_fixture_fits_only_fixed_models():
    fitted = fit_quantiles(_partition("fit", 0, groups=5), COLUMNS, seed=2)
    bundle, _ = calibrate_quantiles(fitted, _partition("calibration", 100))
    result = evaluate_test(bundle, _partition("test", 200))
    assert result.summary["rows"] == 40 and bundle.calibration.n_groups == 20
    assert all(model.n_estimators == 200 for model in fitted.models.values())


def test_invalid_schema_and_duplicate_source_positions_fail_closed(spy):
    fit = _partition("fit", 0)
    with pytest.raises(ValueError, match="feature"):
        fit_quantiles(fit, ["target"], seed=0)
    sources = fit.sources.copy()
    sources.index = ["same"] * len(sources)
    with pytest.raises(ValueError, match="unique"):
        fit_quantiles(Partition("fit", fit.features, fit.targets, sources, fit.weights), COLUMNS, seed=0)
    assert not spy.fits


@pytest.mark.parametrize("identity", ["paper_id", "source_sha256"])
def test_one_paper_or_pdf_cannot_inflate_independent_group_count(spy, identity):
    fit = _partition("fit", 0)
    sources = fit.sources.copy()
    sources[identity] = sources[identity].iloc[0]
    with pytest.raises(ValueError, match="multiple independent groups"):
        fit_quantiles(Partition("fit", fit.features, fit.targets, sources, fit.weights), COLUMNS, seed=0)
    assert not spy.fits


def test_nonfinite_derived_fit_median_fails_before_estimator_fit(spy):
    fit = _partition("fit", 0)
    fit.features[COLUMNS[1]] = 1e308
    with pytest.warns(RuntimeWarning, match="overflow"), pytest.raises(ValueError, match="fit medians"):
        fit_quantiles(fit, COLUMNS, seed=0)
    assert not spy.fits


def test_nonfinite_derived_evaluation_statistics_fail_without_export(spy):
    fitted = fit_quantiles(_partition("fit", 0), COLUMNS, seed=0)
    bundle, _ = calibrate_quantiles(fitted, _partition("calibration", 100))
    test = _partition("test", 200)
    test.targets[:] = 1e308
    with pytest.warns(RuntimeWarning, match="overflow"), pytest.raises(ValueError):
        evaluate_test(bundle, test)
