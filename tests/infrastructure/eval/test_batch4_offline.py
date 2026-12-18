"""Guard scientific denominators and prevent promotion of unverified evidence."""

import math

import pytest

from scripts.eval_batch4_offline import (
    condition_equal,
    feature_vector,
    match_pairs,
    modelability,
    temporal_side,
)


def measurement(**overrides):
    return {"paper_id": "P001", "material_mention": "NVP", "formula": "Na3V2(PO4)3",
            "property": "specific_capacity", "value": 100, "unit": "mAh/g", "c_rate": 1,
            "source": "llm", "grounding_status": "pass", **overrides}


def test_false_training_flag_and_blank_units_are_not_promoted():
    row = measurement(source="regex", unit="", training_eligible=False,
                      formula_value_binding="not_established_at_block_level")
    reasons = modelability(row, require_binding=True)
    assert {"canonical_unit_missing_or_mismatch", "training_eligible_false", "unverified_block_binding"} <= set(reasons)
    assert row["training_eligible"] is False and row["unit"] == ""


def test_missing_explicit_condition_and_extra_condition_do_not_match():
    a = measurement(c_rate=1)
    assert not condition_equal(a, measurement(c_rate=None))
    assert not condition_equal(a, measurement(cycle_number=50))
    assert not condition_equal(a, measurement(temperature_C=math.nan))
    assert condition_equal(a, measurement())


def test_shared_features_do_not_select_pool_dependent_elements():
    a = feature_vector(measurement())
    b = feature_vector(measurement(formula="Na2FePO4F"))
    assert a.keys() == b.keys()
    assert a["el_F"] == 0 and b["el_F"] > 0
    assert "n_dopants" not in a and "struct_O3" not in a


def test_match_conditions_before_one_to_one_assignment():
    gold = [measurement()]
    wrong = measurement(value=100, c_rate=20)
    right = measurement(value=100.5, c_rate=1)
    assert match_pairs(gold, [wrong, right]) == [(0, 1)]
    assert match_pairs(gold, [right, right]) == [(0, 0)]
    assert match_pairs(gold, [measurement(value=102)]) == []
    assert match_pairs(gold, [measurement(unit="")]) == []


@pytest.mark.parametrize("year,side", [
    (2022, "before_cutoff"), (2023, "heldout"), (2026, "heldout"),
    (None, "unknown_or_future"), ("2022", "unknown_or_future"),
    (2027, "unknown_or_future"), (True, "unknown_or_future"),
])
def test_year_cutoff_excludes_unknown_and_future_on_both_sides(year, side):
    assert temporal_side(year) == side


def test_retention_requires_cycle_and_no_rate_conversion():
    row = measurement(property="capacity_retention", unit="%", cycle_number=None)
    assert "cycle_missing" in modelability(row)
    assert not condition_equal(measurement(c_rate=1), measurement(c_rate=None, current_density_mA_g=117))
