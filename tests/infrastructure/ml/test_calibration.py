from __future__ import annotations

import copy
import math
import random

import pytest

from backend.infrastructure.ml.calibration import (
    GENERIC_FEATURE_COLUMNS,
    GroupCalibration,
    SplitConfig,
    apply_group_calibration,
    fit_group_calibration,
    freeze_fit_feature_schema,
    group_worst_residuals,
    interval_metrics,
    prepare_calibration_protocol,
)


def _sources(n: int = 10):
    registry = [{"paper_id": f"P{i}", "sha256": f"{i:064x}"} for i in range(n)]
    registry += [{"paper_id": "GOLD", "sha256": "f" * 64},
                 {"paper_id": "GOLD_ALIAS", "sha256": "f" * 64}]
    rows = [{"paper_id": f"P{i}", "training_row_position": str(i),
             "source_run_dir": "run-A", "source_prediction_row": str(i),
             "target": "100", "feature:el_Na": "0.2", "feature:el_Ti": "0",
             "feature:c_rate": "0.1"} for i in range(n)]
    rows += [{"paper_id": paper, "training_row_position": str(n + index), "target": "irrelevant"}
             for index, paper in enumerate(("GOLD", "GOLD_ALIAS"))]
    return rows, registry


def _config(**kwargs):
    return SplitConfig(min_fit_groups=1, min_calibration_groups=1, min_test_groups=1, **kwargs)


def test_source_partition_excludes_all_gold_pdf_aliases_and_never_splits_cross_run_sources():
    rows, registry = _sources()
    registry.append({"paper_id": "P0_ALIAS", "sha256": f"{0:064x}"})
    rows += [dict(rows[0], source_run_dir="run-B"),
             dict(rows[0], paper_id="P0_ALIAS", training_row_position="new")]
    result = prepare_calibration_protocol(rows, registry, ["GOLD"], config=_config())
    memberships = result["memberships"]
    aliases = [row for row in memberships if row["paper_id"] in {"P0", "P0_ALIAS"}]
    assert len(aliases) == 3
    assert len({row["group_id"] for row in aliases}) == len({row["split"] for row in aliases}) == 1
    gold = {row["paper_id"]: row for row in memberships if row["split"] == "excluded"}
    assert gold["GOLD"]["exclusion_reason"] == "gold_id"
    assert gold["GOLD_ALIAS"]["exclusion_reason"] == "gold_pdf_alias"
    assert result["counts"]["split_groups"] == {"fit": 6, "calibration": 2, "test": 2}
    assert result["counts"]["independent_groups"] == 10
    assert all("target" not in row for row in memberships)


def test_shuffle_and_target_changes_do_not_change_membership():
    rows, registry = _sources()
    original = prepare_calibration_protocol(rows, registry, ["GOLD"], config=_config(seed=7))
    altered = copy.deepcopy(rows)
    for row in altered:
        row["target"] = {"arbitrary": "not a numeric target"}
    random.Random(2).shuffle(altered)
    random.Random(3).shuffle(registry)
    result = prepare_calibration_protocol(altered, registry, ["GOLD"], config=_config(seed=7))
    assert result["memberships"] == original["memberships"]
    assert result["membership_sha256"] == original["membership_sha256"]
    assert result["config_sha256"] == original["config_sha256"]
    assert result["feature_schema"] == original["feature_schema"]


def test_feature_schema_uses_fit_nonzero_elements_and_never_reads_other_splits():
    rows, registry = _sources()
    before = prepare_calibration_protocol(rows, registry, ["GOLD"], config=_config())
    fit = {row["paper_id"] for row in before["memberships"] if row["split"] == "fit"}
    for row in rows:
        if row["paper_id"] in {"GOLD", "GOLD_ALIAS"}:
            continue
        if row["paper_id"] in fit:
            row["feature:el_Fe"] = "0.1"
        else:
            row["feature:el_Fe"] = "not read"
            row["feature:el_Ti"] = "not read either"
            row["feature:c_rate"] = "not read"
    result = prepare_calibration_protocol(rows, registry, ["GOLD"], config=_config())
    schema = result["feature_schema"]
    assert schema["fit_nonzero_element_columns"] == ["feature:el_Fe", "feature:el_Na"]
    assert schema["excluded_element_columns"] == ["feature:el_Ti"]
    assert set(GENERIC_FEATURE_COLUMNS) <= set(schema["columns"])
    assert "drop" in schema["unknown_element_policy"] and "do not renormalize" in schema["unknown_element_policy"]
    assert not schema["target_as_feature_allowed"]
    assert result["membership_sha256"] == before["membership_sha256"]


@pytest.mark.parametrize("column", ["feature:target", "feature:sample_weight", "feature:el_Xx", "feature:surprise", "target"])
def test_feature_schema_rejects_unknown_or_label_columns(column):
    with pytest.raises(ValueError, match="unknown or forbidden"):
        freeze_fit_feature_schema([{column: "0"}], [column])


@pytest.mark.parametrize("value", ["nan", "inf", "not numeric", True, [1]])
def test_feature_schema_rejects_nonfinite_or_invalid_fit_values(value):
    with pytest.raises(ValueError, match="fit feature"):
        freeze_fit_feature_schema([{"feature:el_Na": value}], ["feature:el_Na"])


@pytest.mark.parametrize("failure", ["missing_sha", "invalid_sha", "conflicting_sha", "unmapped_paper", "missing_gold", "wrong_row_sha", "blank_row_sha", "no_anchor", "duplicate_source"])
def test_source_preparation_fails_closed(failure):
    rows, registry = _sources()
    gold = ["GOLD"]
    if failure == "missing_sha":
        registry[0].pop("sha256")
    elif failure == "invalid_sha":
        registry[0]["sha256"] = "not SHA"
    elif failure == "conflicting_sha":
        registry.append({"paper_id": "P0", "sha256": "a" * 64})
    elif failure == "unmapped_paper":
        rows[0]["paper_id"] = "UNMAPPED"
    elif failure == "missing_gold":
        gold = ["UNMAPPED_GOLD"]
    elif failure in {"wrong_row_sha", "blank_row_sha"}:
        rows[0]["source_sha256"] = "b" * 64 if failure == "wrong_row_sha" else ""
    elif failure == "no_anchor":
        rows[0].pop("training_row_position")
        rows[0].pop("source_prediction_row")
    elif failure == "duplicate_source":
        rows.append(dict(rows[0]))
    with pytest.raises(ValueError):
        prepare_calibration_protocol(rows, registry, gold, config=_config())


def test_default_minimum_independent_groups_cannot_be_satisfied_by_more_rows():
    rows, registry = _sources(10)
    for i in range(100):
        rows.append(dict(rows[0], training_row_position=f"repeat{i}"))
    with pytest.raises(ValueError, match="independent calibration groups"):
        prepare_calibration_protocol(rows, registry, ["GOLD"])


def test_mapping_api_keeps_numeric_zero_source_anchor():
    rows, registry = _sources()
    rows[0] = {"paper_id": "P0", "source_record_position": 0, "target": "unused"}
    result = prepare_calibration_protocol(rows, registry, ["GOLD"], config=_config())
    first = next(row for row in result["memberships"] if row["paper_id"] == "P0")
    assert first["source_record_position"] == "0"


def test_decimal_split_fraction_does_not_lose_one_group_at_binary_boundary():
    rows, registry = _sources(100)
    config = _config(calibration_fraction=0.29, test_fraction=0.11, fit_fraction=0.6)
    result = prepare_calibration_protocol(rows, registry, ["GOLD"], config=config)
    assert result["counts"]["split_groups"] == {"fit": 60, "calibration": 29, "test": 11}


@pytest.mark.parametrize("config", [SplitConfig(seed=True), SplitConfig(calibration_fraction=0.0),
                                    SplitConfig(coverage=1.0), SplitConfig(min_test_groups=0),
                                    SplitConfig(test_fraction=0.3)])
def test_invalid_split_config_is_rejected(config):
    with pytest.raises(ValueError):
        config.validate()


def test_group_quantile_matches_hand_calculation_and_duplicate_rows_do_not_add_groups():
    values, low, high, groups = [2, 4, 7, 10], [0] * 4, [2, 2, 3, 5], ["a", "b", "c", "d"]
    assert group_worst_residuals(values, low, high, groups) == {"a": 0, "b": 2, "c": 4, "d": 5}
    result = fit_group_calibration(values, low, high, groups, coverage=0.6, min_groups=4)
    assert result.n_groups == 4 and result.rank == 3 and result.quantile == 4
    repeated = fit_group_calibration(values + [4] * 40, low + [0] * 40, high + [2] * 40,
                                     groups + ["b"] * 40, coverage=0.6, min_groups=4)
    assert repeated == result
    assert apply_group_calibration([0, 2], [3, 4], result) == ([-4, -2], [7, 8])


def test_test_labels_cannot_change_calibration_quantity_when_only_calibration_is_passed():
    source = {"calibration": ([1, 3, 6, 8], [0] * 4, [2] * 4, ["a", "b", "c", "d"]),
              "test": [100, 200]}
    before = fit_group_calibration(*source["calibration"], coverage=0.6, min_groups=4)
    source["test"] = [-1e9, 1e9]
    assert fit_group_calibration(*source["calibration"], coverage=0.6, min_groups=4) == before


def test_interval_metrics_use_closed_bounds_and_distinguish_macro_and_whole_group():
    metrics = interval_metrics([0, 1, 3], [0, 0, 0], [0, 0, 3], ["a", "a", "b"])
    assert metrics == {"rows": 3, "n_groups": 2, "row_coverage": 2 / 3,
                       "macro_group_coverage": 0.75, "whole_group_coverage": 0.5,
                       "mean_width": 1, "median_width": 0, "macro_group_mean_width": 1.5}


def test_interval_metrics_keep_finite_even_width_midpoints_finite():
    result = interval_metrics([0, 0], [0, 0], [1e308, 1e308], ["a", "b"])
    assert result["median_width"] == 1e308
    assert all(math.isfinite(value) for value in result.values())


@pytest.mark.parametrize("args", [([], [], [], []), ([1], [0, 1], [2], ["a"]),
                                  ([1], [0], [2], ["a", "b"]), ([[1]], [0], [2], ["a"]),
                                  ([math.nan], [0], [2], ["a"]), ([1], [0], [math.inf], ["a"]),
                                  ([1], [2], [0], ["a"]), ([True], [0], [2], ["a"]),
                                  ([1], [0], [2], [""]), ([1], [0], [2], [1]),
                                  ([1], [0], [2], "a"), ([1], 0, [2], ["a"]),
                                  ([1e308], [-1e308], [-1e308], ["a"])])
def test_residual_api_rejects_wrong_shapes_nonfinite_and_crossed_bounds(args):
    with pytest.raises(ValueError):
        group_worst_residuals(*args)


@pytest.mark.parametrize("coverage", [0, 1, -0.1, True, math.inf, math.nan])
def test_calibration_rejects_invalid_coverage(coverage):
    with pytest.raises(ValueError, match="coverage"):
        fit_group_calibration([1], [0], [2], ["a"], coverage=coverage, min_groups=1)


def test_calibration_rejects_small_samples_and_unavailable_finite_quantile():
    with pytest.raises(ValueError, match="too few independent"):
        fit_group_calibration([1] * 30, [0] * 30, [2] * 30, ["a"] * 30)
    with pytest.raises(ValueError, match="rank exceeds"):
        fit_group_calibration([1, 1], [0, 0], [2, 2], ["a", "b"], coverage=0.99, min_groups=1)


def test_quantile_rank_uses_exact_decimal_coverage_boundary():
    result = fit_group_calibration(list(range(99)), [0] * 99, [0] * 99,
                                   [f"g{i}" for i in range(99)], coverage=0.07)
    assert result.rank == 7 and result.quantile == 6


@pytest.mark.parametrize("offset", [-1, math.nan, math.inf, True])
def test_apply_rejects_invalid_offset(offset):
    with pytest.raises(ValueError, match="quantile"):
        apply_group_calibration([0], [1], GroupCalibration(0.8, 20, 17, offset, {}))


def test_apply_rejects_overflow_even_when_inputs_and_offset_are_finite():
    with pytest.raises(ValueError, match="finite"):
        apply_group_calibration([0], [1e308], GroupCalibration(0.8, 20, 17, 1e308, {}))


def test_residual_api_rejects_nonrepresentable_numeric_input_with_validation_error():
    with pytest.raises(ValueError, match="finite representable"):
        group_worst_residuals([10**1000], [0], [1], ["a"])
