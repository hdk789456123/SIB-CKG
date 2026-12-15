from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import GradientBoostingRegressor, HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression

from backend.infrastructure.ml.explain import explain_model


def _synthetic():
    random = np.random.default_rng(12)
    frame = pd.DataFrame({"el_Ni": random.uniform(0, 1, 100),
                          "voltage_high_V": random.uniform(3.8, 4.5, 100),
                          "unreported_condition": np.nan})
    target = 70 + 80 * frame["el_Ni"] + 8 * frame["voltage_high_V"]
    meta = pd.DataFrame({"paper_id": [f"PTEST{i // 10}" for i in range(len(frame))]})
    return frame, target, meta


@pytest.mark.skipif(importlib.util.find_spec("shap") is None, reason="requires shap (project research extra)")
def test_real_tree_shap_writes_four_plots_with_reconstructable_attributions(tmp_path):
    X, y, meta = _synthetic()
    model = HistGradientBoostingRegressor(max_iter=30, min_samples_leaf=5, random_state=0).fit(X, y)
    result = explain_model(model, X, y, tmp_path, sample_metadata=meta, seed=7, max_samples=35)
    assert result["method"] == "shap.TreeExplainer"
    assert result["shap_version"]
    assert result["shap_four_figures_complete"] and result["figure_count"] == 4
    assert result["plot_errors"] == {}
    assert {Path(path).name for path in result["figures"]} == {
        "shap_global_bar.png", "shap_beeswarm.png", "shap_dependence.png", "shap_local_waterfall.png",
    }
    assert all(Path(path).stat().st_size > 1000 for path in result["figures"])
    samples = pd.read_csv(tmp_path / "explanation_samples.csv")
    attributions = pd.read_csv(tmp_path / "shap_values.csv")
    assert len(samples) == len(attributions) == 35
    assert samples["training_row_position"].tolist() == result["sample_positions"]
    assert samples["paper_id"].tolist() == meta.iloc[result["sample_positions"]]["paper_id"].tolist()
    assert np.allclose(attributions[list(X.columns)].sum(axis=1) + attributions["base_value"],
                       samples["prediction"])
    assert "unreported_condition" in result["zero_attribution_features_omitted"]
    local = result["local_sample"]
    assert local["training_row_position"] in result["sample_positions"]
    assert local["paper_id"] == meta.iloc[local["training_row_position"]]["paper_id"]


def test_unsupported_model_is_explicit_non_shap_fallback_and_removes_stale_shap_files(tmp_path):
    X, y, meta = _synthetic()
    X = X.drop(columns="unreported_condition")
    model = LinearRegression().fit(X, y)
    (tmp_path / "figures").mkdir()
    (tmp_path / "figures/shap_global_bar.png").write_bytes(b"old artifact")
    (tmp_path / "shap_values.csv").write_text("old attribution")
    result = explain_model(model, X, y, tmp_path, sample_metadata=meta, max_samples=30)
    assert result["method"] == "permutation"
    assert result["fallback_reason"]
    assert not result["shap_four_figures_complete"] and result["figure_count"] == 1
    assert not (tmp_path / "shap_values.csv").exists()
    assert not (tmp_path / "figures/shap_global_bar.png").exists()
    assert Path(result["figures"][0]).name == "permutation_importance.png"


@pytest.mark.skipif(importlib.util.find_spec("shap") is None, reason="requires shap (project research extra)")
def test_constant_model_does_not_generate_four_uninformative_figures(tmp_path):
    X, _, meta = _synthetic()
    y = pd.Series(np.full(len(X), 100.0))
    model = HistGradientBoostingRegressor(max_iter=5, random_state=0).fit(X, y)
    result = explain_model(model, X, y, tmp_path, sample_metadata=meta, max_samples=20)
    assert result["method"] == "shap.TreeExplainer"
    assert result["figure_count"] == 0 and not result["shap_four_figures_complete"]
    assert "zero" in result["omitted_reason"]
    assert (tmp_path / "shap_values.csv").exists()


@pytest.mark.skipif(importlib.util.find_spec("shap") is None, reason="requires shap (project research extra)")
def test_property_training_card_weights_and_grouped_validation(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[3] / "scripts/train_property_models.py"
    spec = importlib.util.spec_from_file_location("train_property_models", path)
    assert spec and spec.loader
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    source = tmp_path / "synthetic_source"
    source.mkdir()
    records, materials = [], []
    for i in range(60):
        nickel = (i % 10 + 1) / 12
        formula = f"Na0.67Ni{nickel:.4f}Mn{1 - nickel:.4f}O2"
        pid = f"PTEST{i // 10}"
        records.append({"paper_id": pid, "material_mention": formula, "formula": formula,
                        "property": "specific_capacity", "value": 80 + 100 * nickel,
                        "unit": "mAh/g", "voltage_high_V": 4.3, "c_rate": 0.1,
                        "grounding_status": "pass", "grounding_similarity": 0.5 + 0.1 * (i % 6)})
        materials.append({"paper_id": pid, "mention": formula, "formula": formula, "structure_type": "P2"})
    records.append({"paper_id": "PTEST0", "material_mention": materials[0]["mention"],
                    "formula": materials[0]["formula"], "property": "specific_capacity",
                    "value": 95.0, "unit": "%", "plausibility": "implausible",
                    "grounding_status": "pass"})
    for name, rows in (("predictions.jsonl", records), ("materials.jsonl", materials)):
        (source / name).write_text("".join(json.dumps(row) + "\n" for row in rows))
    (source / "manifest.json").write_text(json.dumps({"postprocess_version": "synthetic-test", "corpus_complete": False}))
    point_fits, quantile_fits = [], []
    original_point_fit = HistGradientBoostingRegressor.fit
    original_quantile_fit = GradientBoostingRegressor.fit

    def point_fit(self, X, y, sample_weight=None, **kwargs):
        point_fits.append((len(X), None if sample_weight is None else np.asarray(sample_weight).copy()))
        return original_point_fit(self, X, y, sample_weight=sample_weight, **kwargs)

    def quantile_fit(self, X, y, sample_weight=None, **kwargs):
        quantile_fits.append(None if sample_weight is None else np.asarray(sample_weight).copy())
        return original_quantile_fit(self, X, y, sample_weight=sample_weight, **kwargs)

    monkeypatch.setattr(HistGradientBoostingRegressor, "fit", point_fit)
    monkeypatch.setattr(GradientBoostingRegressor, "fit", quantile_fit)
    out = tmp_path / "model"
    assert script.main(["--run-dir", str(source), "--out-dir", str(out), "--seed", "2",
                        "--explain-max-samples", "35"]) == 0
    card = json.loads((out / "model_card.json").read_text())
    assert card["rows"] == 60 and card["papers"] == 6
    assert card["task"]["property"] == "specific_capacity"
    assert card["task"]["unit"] == ["mAh/g"]
    assert card["validation"]["splitter"] == "GroupKFold"
    assert card["validation"]["train_test_papers_disjoint"]
    assert all(not set(fold["train_papers"]) & set(fold["test_papers"])
               for fold in card["validation"]["folds"])
    assert card["weights"]["non_unit_rows"] > 0
    assert card["explanation"]["shap_four_figures_complete"]
    assert all(weights is not None for _, weights in point_fits)
    assert any(size == 60 for size, _ in point_fits)  # final point fit receives full training weights
    assert len(quantile_fits) == 18 and all(weights is not None for weights in quantile_fits)
    assert sum(len(weights) == 60 for weights in quantile_fits) == 3
    assert card["validation"]["intervals"]["all_rows_predicted_once"]
    assert card["validation"]["intervals"]["train_test_papers_disjoint"]
    oof = pd.read_csv(out / "interval_oof_predictions.csv")
    assert len(oof) == 60 and oof["training_row_position"].is_unique
    assert oof.groupby("paper_id")["fold"].nunique().eq(1).all()
    assert set(oof["source_run_dir"]) == {str(source.resolve())}
    assert sorted(oof["source_prediction_row"]) == list(range(60))
    assert all(len(fold["folds"]) == 3 for fold in card["validation"]["scores"]["ridge"]["alpha_selection"])
    assert card["sources"][0]["sha256"]["predictions.jsonl"]
    assert card["library_versions"]["scikit-learn"]
    assert script._json_finite({"undefined_r2": float("nan")}) == {"undefined_r2": None}
    assert (out / "point_model.pkl").exists() and (out / "model.pkl").exists()
