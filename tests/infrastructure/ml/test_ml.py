from __future__ import annotations

import numpy as np
import pandas as pd

from backend.infrastructure.ingestion.llm_extraction.schemas import (
    MaterialRecord,
    MeasurementRecord,
)
from backend.infrastructure.ml.dataset import build_table
from backend.infrastructure.ml.explain import global_importance
from backend.infrastructure.ml.features import featurize
from backend.infrastructure.ml.predictor import PropertyPredictor
from backend.infrastructure.ml.train import cross_validate, fit_quantile_models, gradient_boosting


def _rec(paper: str, formula: str, value: float, **kw: object) -> MeasurementRecord:
    return MeasurementRecord.model_validate(
        {"paper_id": paper, "material_mention": formula, "formula": formula, "property": "specific_capacity",
         "value": value, "unit": "mAh/g", "grounding_status": "pass", **kw}
    )


def test_featurize_composition_conditions_and_unparseable() -> None:
    features = featurize(_rec("P1", "Na2/3Ni1/3Mn2/3O2", 100, c_rate=0.1, current_density_mA_g=100, cycle_number=50),
                         structure_type="P2", dopants=["Ti"])
    assert features is not None
    assert features["family_layered_oxide"] == 1.0 and features["struct_P2"] == 1.0 and features["n_dopants"] == 1.0
    assert abs(features["log_current_density"] - 2.0) < 1e-9 and np.isnan(features["voltage_high_V"])
    assert featurize(_rec("P1", "NVP", 100)) is None


def test_build_table_filters_and_groups() -> None:
    records = [
        _rec("P1", "Na0.67Ni0.33Mn0.67O2", 120),
        _rec("P2", "Na3V2(PO4)3", 110),
        _rec("P3", "Na0.67MnO2", 150, grounding_status="fail"),
        _rec("P4", "NVP", 100),
        _rec("P5", "Na0.67MnO2", 9999, plausibility="implausible"),
        _rec("P6", "Na0.67MnO2", 1.0, property="capacity_retention"),
    ]
    materials = [MaterialRecord(paper_id="P1", mention="Na0.67Ni0.33Mn0.67O2", structure_type="P2", dopants="Mg")]
    table = build_table(records, materials, property_name="specific_capacity")
    assert list(table.groups) == ["P1", "P2"] and table.X.shape[0] == 2
    assert table.dropped == {"wrong_property": 1, "ungrounded": 1, "implausible": 1, "no_formula": 1}
    assert table.X.loc[0, "struct_P2"] == 1.0 and table.X.loc[0, "n_dopants"] == 1.0


def _synthetic(n_papers: int = 24, per_paper: int = 4, seed: int = 0) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    rng = np.random.default_rng(seed)
    rows, ys, groups = [], [], []
    for paper in range(n_papers):
        mn = rng.uniform(0.2, 0.9)
        for _ in range(per_paper):
            high = rng.uniform(3.8, 4.5)
            rows.append({"el_Mn": mn, "el_Ni": 1 - mn, "voltage_high_V": high, "log_cycle_number": rng.uniform(0, 3)})
            ys.append(60 + 120 * (1 - mn) + 30 * (high - 3.8) + rng.normal(0, 3))
            groups.append(f"P{paper}")
    return pd.DataFrame(rows), pd.Series(ys), pd.Series(groups)


def test_grouped_cv_beats_mean_baseline_and_never_splits_a_paper() -> None:
    X, y, groups = _synthetic()
    results = cross_validate(X, y, groups, n_splits=4)
    assert results["gradient_boosting"]["mae_mean"] < results["mean_baseline"]["mae_mean"] * 0.6
    assert results["gradient_boosting"]["folds"] == 4
    from sklearn.model_selection import GroupKFold

    for train, test in GroupKFold(n_splits=4).split(X, y, groups):
        assert not set(groups.iloc[train]) & set(groups.iloc[test])


def test_importance_ranks_informative_feature_first_and_predictor_interval() -> None:
    X, y, groups = _synthetic()
    model = gradient_boosting().fit(X, y)
    assert global_importance(model, X, y).index[0] == "el_Ni" or global_importance(model, X, y).index[0] == "el_Mn"
    bundle = fit_quantile_models(X, y)
    predictor = PropertyPredictor(bundle, "specific_capacity")
    low_mn = predictor.predict(_rec("Px", "Na0.67Ni0.8Mn0.2O2", 0, voltage_high_V=4.4))
    high_mn = predictor.predict(_rec("Py", "Na0.67Ni0.2Mn0.8O2", 0, voltage_high_V=4.4))
    assert low_mn is not None and high_mn is not None
    assert low_mn.low <= low_mn.value <= low_mn.high and low_mn.value > high_mn.value
    assert predictor.predict(_rec("Pz", "NVP", 0)) is None
    assert predictor.predict(_rec("Pwrong", "Na0.67MnO2", 0, property="capacity_retention", unit="%")) is None
    assert predictor.predict(_rec("Pwrong-unit", "Na0.67MnO2", 0, unit="Ah/kg")) is None
