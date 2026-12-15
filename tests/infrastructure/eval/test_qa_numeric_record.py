from __future__ import annotations

import json
import math

import pytest
from pydantic import ValidationError

from backend.infrastructure.eval.numeric_contract import (
    strict_json_object,
    validate_numeric_reference,
)
from backend.infrastructure.eval.qa_eval import BenchmarkItem, score_item


def _record(**updates):
    return {"material": "Sample-A", "property": "specific_capacity", "value": 150,
            "unit": "mAh/g", "conditions": {"c_rate": 1, "cycle_number": 100}, **updates}


def _item(**updates):
    return BenchmarkItem(id="A-structured", category="numeric", question="Capacity of Sample-A at 1C after 100 cycles?",
                         answer_format="numeric_record", expected_record=_record(), **updates)


def _answer(record):
    return json.dumps({"record": record})


def test_correct_structured_record_checks_every_association_and_reference():
    item = _item(expected_value=150, expected_unit="mAh/g", expected_papers=["P1"])
    result = score_item(item, _answer(_record()), ["P1"])
    assert result["correct"] is True
    assert result["numeric_record_eligible"] is result["numeric_record_scored"] is True
    assert result["record_parsed"] is result["reference_valid"] is result["conditions_checked"] is True
    assert all(result[key] is True for key in (
        "value_correct", "unit_correct", "property_correct", "material_correct", "conditions_correct",
    ))
    assert result["condition_semantic_scoring"] == "explicit_numeric_record_v1"
    assert result["citation_precision"] == result["citation_recall"] == 1
    assert result["unscored_reason"] is None


@pytest.mark.parametrize(("updates", "failed_component"), [
    ({"value": 145}, "value_correct"),
    ({"value": 0.15, "unit": "Ah/g"}, "unit_correct"),
    ({"unit": "Wh/kg"}, "unit_correct"),
    ({"property": "capacity_retention"}, "property_correct"),
    ({"material": "SampleA"}, "material_correct"),
    ({"material": "sample-A"}, "material_correct"),
    ({"material": "Sample-A2"}, "material_correct"),
    ({"conditions": {"c_rate": 5, "cycle_number": 100}}, "conditions_correct"),
    ({"conditions": {"c_rate": 1, "cycle_number": 101}}, "conditions_correct"),
    ({"conditions": {"c_rate": 1}}, "conditions_correct"),
    ({"conditions": {"current_density_mA_g": 100, "cycle_number": 100}}, "conditions_correct"),
    ({"conditions": {"c_rate": 1, "cycle_number": 100, "temperature_C": 25}}, "conditions_correct"),
])
def test_valid_record_mismatches_are_scored_errors(updates, failed_component):
    result = score_item(_item(), _answer(_record(**updates)))
    assert result["scored"] is result["numeric_record_scored"] is result["record_parsed"] is True
    assert result["correct"] is False and result[failed_component] is False
    assert result["unscored_reason"] is None


def test_material_whitespace_is_the_only_label_normalization():
    item = _item()
    item.expected_record["material"] = "Sample-A electrode"
    result = score_item(item, _answer(_record(material="  Sample-A\n electrode  ")))
    assert result["material_correct"] is result["correct"] is True


def test_unit_typography_is_accepted_without_scale_conversion():
    assert score_item(_item(), _answer(_record(unit="mAh $g^{-1}$")))["correct"] is True
    assert score_item(_item(), _answer(_record(value=0.15, unit="Ah/g")))["correct"] is False


def test_value_tolerance_uses_reference_denominator_and_never_relaxes_conditions():
    assert score_item(_item(), _answer(_record(value=153)))["value_correct"] is True
    assert score_item(_item(), _answer(_record(value=153.01)))["value_correct"] is False
    result = score_item(_item(), _answer(_record(conditions={"c_rate": 1.001, "cycle_number": 100})))
    assert result["conditions_correct"] is False
    floating_noise = score_item(_item(), _answer(_record(conditions={"c_rate": 1.0000000000000002, "cycle_number": 100})))
    assert floating_noise["conditions_correct"] is True


def test_zero_value_reference_only_accepts_exact_zero():
    item = _item()
    item.expected_record["value"] = 0
    assert score_item(item, _answer(_record(value=0)))["value_correct"] is True
    assert score_item(item, _answer(_record(value=1e-15)))["value_correct"] is False


@pytest.mark.parametrize("record", [
    _record(value=True), _record(value="150"), _record(value=None),
    _record(value=float("nan")), _record(value=float("inf")),
    _record(material=""), _record(property="unknown"), _record(unit=None),
    _record(conditions={}), _record(conditions=None),
    _record(conditions={"c_rate": "1"}), _record(conditions={"c_rate": True}),
    _record(conditions={"c_rate": None}), _record(conditions={"c_rate": float("inf")}),
    _record(conditions={"unknown": 1}), _record(conditions={"cycle_number": 100.5}),
    _record(conditions={"cycle_number": -1}), _record(conditions={"c_rate": 0}),
    _record(conditions={"voltage_low_V": 4.5, "voltage_high_V": 2}),
    {**_record(), "other": 1}, {key: value for key, value in _record().items() if key != "property"},
])
def test_invalid_answer_record_cannot_be_scored(record):
    result = score_item(_item(), _answer(record))
    assert result["reference_valid"] is True
    assert result["scored"] is result["numeric_record_scored"] is result["record_parsed"] is False
    assert result["correct"] is False and result["unscored_reason"]
    assert "value_correct" not in result and "conditions_correct" not in result


@pytest.mark.parametrize("answer", [
    "150 mAh/g at 1C after 100 cycles", "[]", "null", "{broken",
    '{"record":{},"record":{}}', '{"record":{"conditions":{"c_rate":1,"c_rate":2}}}',
    '{"record":{},"extra":1}', '{"records":[]}',
    '{"record":' + json.dumps(_record()) + '} {"another":1}',
    '{"record":' + json.dumps(_record()) + ',"extra":NaN}',
    '{"record":' + json.dumps(_record()) + ',"extra":1e999}',
])
def test_ambiguous_or_nonfinite_json_answers_are_unscored(answer):
    result = score_item(_item(), answer)
    assert result["scored"] is result["record_parsed"] is False
    assert result["unscored_reason"]


def test_single_fenced_json_record_is_supported():
    assert score_item(_item(), "```json\n" + _answer(_record()) + "\n```")["correct"] is True


def test_two_answer_records_cannot_supply_each_others_material_or_conditions():
    answer = json.dumps({"record": [_record(material="Other"), _record(value=40)]})
    result = score_item(_item(), answer)
    assert result["scored"] is result["correct"] is False


@pytest.mark.parametrize(("mutation", "reason"), [
    ({"category": "aggregate"}, "reference_category_must_be_numeric"),
    ({"answerable": False}, "reference_must_be_answerable"),
    ({"expected_record": None}, "reference_wrong_record_schema"),
    ({"expected_record": _record(conditions={})}, "reference_conditions_must_be_explicit_known_fields"),
    ({"expected_record": _record(unit="Ah/g")}, "reference_property_unit_mismatch"),
    ({"expected_record": _record(value=True)}, "reference_value_must_be_finite_number"),
    ({"expected_record": _record(conditions={"cycle_number": 100.5})}, "reference_cycle_number_must_be_nonnegative_integer"),
    ({"expected_value": 149}, "reference_legacy_value_conflict"),
    ({"expected_unit": "%"}, "reference_legacy_unit_conflict"),
    ({"tolerance": -0.1}, "reference_invalid_tolerance"),
    ({"tolerance": 1.1}, "reference_invalid_tolerance"),
    ({"tolerance": float("nan")}, "reference_invalid_tolerance"),
    ({"tolerance": float("inf")}, "reference_invalid_tolerance"),
])
def test_bad_reference_is_checked_before_correct_answer_or_refusal(mutation, reason):
    item = _item().model_copy(update=mutation)
    for answer in (_answer(_record()), "No sufficient evidence is available."):
        result = score_item(item, answer)
        assert result["reference_valid"] is result["scored"] is False
        assert result["correct"] is result["record_parsed"] is False
        assert result["unscored_reason"] == reason


def test_refusal_is_unscored_for_a_valid_structured_reference():
    result = score_item(_item(), "No sufficient evidence is available.")
    assert result["reference_valid"] is result["refused"] is True
    assert result["scored"] is result["correct"] is result["conditions_checked"] is False
    assert result["unscored_reason"] == "refusal"


def test_reference_validation_and_strict_parser_public_interfaces():
    record, error = validate_numeric_reference(_item())
    assert error is None and record == _record()
    payload, error = strict_json_object(_answer(_record()))
    assert error is None and payload == {"record": _record()}
    assert strict_json_object('{"a":NaN}')[1] == "non_finite_json_number"
    assert strict_json_object('{"a":1e999}')[1] == "non_finite_json_number"
    assert strict_json_object('{"a":1,"a":2}')[1] == "duplicate_json_key"
    assert validate_numeric_reference(_item().model_copy(update={"tolerance": True}))[1] == "invalid_tolerance"


def test_legacy_numeric_contract_keeps_value_only_scoring_and_unchecked_conditions():
    legacy = BenchmarkItem(id="legacy", category="numeric", question="Capacity at 1C?",
                           expected_value=150, expected_unit="mAh/g")
    result = score_item(legacy, "150 mAh/g at 5C")
    assert result["correct"] is True and result["conditions_checked"] is False
    assert result["condition_semantic_scoring"] == "not_implemented"
    assert "numeric_record_eligible" not in result


@pytest.mark.parametrize("field", ["expected_value", "tolerance"])
@pytest.mark.parametrize("json_load", [False, True])
def test_boolean_reference_numbers_remain_invalid_after_real_model_loading(field, json_load):
    payload = _item().model_dump()
    payload["expected_record"]["value"] = 1
    payload[field] = True
    item = BenchmarkItem.model_validate_json(json.dumps(payload)) if json_load else BenchmarkItem(**payload)
    assert getattr(item, field) is True
    result = score_item(item, _answer(_record(value=1)))
    assert result["reference_valid"] is result["correct"] is result["scored"] is False
    assert result["unscored_reason"].startswith("reference_")
    # Saving and reloading an invalid reference cannot silently repair its type.
    reloaded = BenchmarkItem.model_validate_json(item.model_dump_json())
    assert validate_numeric_reference(reloaded)[1] is not None


def test_legacy_bool_value_and_tolerance_keep_their_existing_numeric_behavior():
    item = BenchmarkItem(id="legacy-bool", category="numeric", question="How much?",
                         expected_value=True, tolerance=True)
    assert score_item(item, "1")["correct"] is True


@pytest.mark.parametrize("material", ["Not reported Sample-A", "Cannot answer electrode", "No sufficient evidence material"])
def test_valid_structured_material_labels_are_not_free_text_refusals(material):
    payload = _item().model_dump()
    payload["expected_record"]["material"] = material
    item = BenchmarkItem(**payload)
    result = score_item(item, _answer(_record(material=material)))
    assert result["refused"] is False
    assert result["correct"] is result["scored"] is result["record_parsed"] is True


def test_invalid_json_record_with_refusal_words_is_a_schema_failure_not_refusal():
    answer = json.dumps({"record": {"material": "Not reported Sample-A"}})
    result = score_item(_item(), answer)
    assert result["refused"] is False and result["scored"] is False
    assert result["unscored_reason"] == "wrong_record_schema"


@pytest.mark.parametrize("depth", [80, 1500])
def test_untrusted_deep_json_is_unscored_instead_of_crashing(depth):
    answer = '{"record":' + "[" * depth + "0" + "]" * depth + "}"
    payload, error = strict_json_object(answer)
    assert payload is None and error == "json_too_deep"
    result = score_item(_item(), answer)
    assert result["scored"] is result["record_parsed"] is result["correct"] is False
    assert result["unscored_reason"] == "json_too_deep"


@pytest.mark.parametrize("unit", ["MAh/g", "mah/g", "mAH/g", "mAh/G"])
def test_si_unit_prefix_and_symbol_case_are_not_erased(unit):
    result = score_item(_item(), _answer(_record(unit=unit)))
    assert result["scored"] is True and result["unit_correct"] is result["correct"] is False
    payload = _item().model_dump()
    payload["expected_record"]["unit"] = unit
    reference = BenchmarkItem.model_validate_json(json.dumps(payload))
    assert validate_numeric_reference(reference)[1] == "property_unit_mismatch"
    legacy_conflict = _item(expected_unit=unit)
    assert validate_numeric_reference(legacy_conflict)[1] == "legacy_unit_conflict"


@pytest.mark.parametrize(("property_name", "canonical", "written"), [
    ("specific_capacity", "mAh/g", r"$\mathrm{mAh}\,g^{-1}$"),
    ("specific_capacity", "mAh/g", "mAh g⁻¹"),
    ("specific_capacity", "mAh/g", "mAh·g<sup>-1</sup>"),
    ("energy_density", "Wh/kg", "Wh kg⁻¹"),
    ("diffusion_coefficient", "cm2/s", "cm² s⁻¹"),
    ("average_voltage", "V", r"$\mathrm{V}$"),
])
def test_enumerated_case_preserving_unit_typography_is_supported(property_name, canonical, written):
    payload = _item().model_dump()
    payload["expected_record"].update(property=property_name, unit=canonical)
    item = BenchmarkItem(**payload)
    result = score_item(item, _answer(_record(property=property_name, unit=written)))
    assert result["unit_correct"] is result["correct"] is True


def test_small_condition_values_do_not_gain_an_absolute_tolerance():
    payload = _item().model_dump()
    payload["expected_record"]["conditions"] = {"c_rate": 1e-20}
    item = BenchmarkItem(**payload)
    result = score_item(item, _answer(_record(conditions={"c_rate": 9e-13})))
    assert result["scored"] is True and result["conditions_correct"] is False


def test_zero_condition_matches_only_exact_zero():
    payload = _item().model_dump()
    payload["expected_record"]["conditions"] = {"temperature_C": 0}
    item = BenchmarkItem(**payload)
    assert score_item(item, _answer(_record(conditions={"temperature_C": 0})))["conditions_correct"] is True
    result = score_item(item, _answer(_record(conditions={"temperature_C": 1e-20})))
    assert result["scored"] is True and result["conditions_correct"] is False


@pytest.mark.parametrize(("field", "number"), [
    ("expected_value", "150"), ("expected_value", "1.5e2"),
    ("tolerance", "0.02"), ("tolerance", "nan"), ("tolerance", "inf"),
])
@pytest.mark.parametrize("json_load", [False, True])
def test_numeric_metadata_strings_are_rejected_at_real_model_entry(field, number, json_load):
    payload = _item().model_dump()
    payload[field] = number
    with pytest.raises(ValidationError, match=f"invalid numeric metadata: {field}"):
        if json_load:
            BenchmarkItem.model_validate_json(json.dumps(payload))
        else:
            BenchmarkItem(**payload)


@pytest.mark.parametrize("json_load", [False, True])
def test_legacy_numeric_metadata_strings_keep_existing_float_conversion(json_load):
    payload = {"id": "legacy-strings", "category": "numeric", "question": "Capacity?",
               "expected_value": "150", "expected_unit": "mAh/g", "tolerance": "0.02"}
    item = BenchmarkItem.model_validate_json(json.dumps(payload)) if json_load else BenchmarkItem(**payload)
    assert item.expected_value == 150.0 and item.tolerance == 0.02
    assert score_item(item, "150 mAh/g")["correct"] is True


@pytest.mark.parametrize(("ulps", "matches"), [(1, True), (8, True), (9, False)])
def test_condition_tolerance_is_bounded_to_eight_machine_epsilon(ulps, matches):
    rate = 1.0
    for _ in range(ulps):
        rate = math.nextafter(rate, math.inf)
    result = score_item(_item(), _answer(_record(conditions={"c_rate": rate, "cycle_number": 100})))
    assert result["scored"] is True and result["conditions_correct"] is matches


def test_condition_difference_within_old_relative_tolerance_is_still_a_mismatch():
    result = score_item(_item(), _answer(_record(conditions={"c_rate": 1 + 1e-13, "cycle_number": 100})))
    assert result["scored"] is True and result["conditions_correct"] is False


@pytest.mark.parametrize(("target", "property_name", "unit", "actual"), [
    (1.0, "average_voltage", "V", 1.02),
    (1.0, "average_voltage", "V", 0.98),
    (-1.0, "average_voltage", "V", -1.02),
    (-1.0, "average_voltage", "V", -0.98),
    (3.6, "average_voltage", "V", 3.672),
    (3.6, "average_voltage", "V", 3.528),
    (-3.6, "average_voltage", "V", -3.672),
    (-3.6, "average_voltage", "V", -3.528),
    (7e-15, "diffusion_coefficient", "cm2/s", 7.14e-15),
    (7e-15, "diffusion_coefficient", "cm2/s", 6.86e-15),
    (-7e-15, "diffusion_coefficient", "cm2/s", -7.14e-15),
    (-7e-15, "diffusion_coefficient", "cm2/s", -6.86e-15),
])
def test_two_percent_decimal_boundaries_survive_float_rounding(target, property_name, unit, actual):
    reference = _record(value=target, property=property_name, unit=unit, conditions={"c_rate": 1})
    payload = _item().model_dump()
    payload["expected_record"] = reference
    result = score_item(BenchmarkItem(**payload), _answer({**reference, "value": actual}))
    assert result["scored"] is result["value_correct"] is result["correct"] is True


@pytest.mark.parametrize(("target", "actual"), [
    (1.0, 1.0200000001), (1.0, 0.9799999999),
    (-1.0, -1.0200000001), (-1.0, -0.9799999999),
    (3.6, 3.6720000001), (3.6, 3.5279999999),
    (7e-15, 7.140000001e-15), (7e-15, 6.859999999e-15),
])
def test_visible_values_outside_two_percent_still_fail(target, actual):
    reference = _record(value=target)
    payload = _item().model_dump()
    payload["expected_record"] = reference
    result = score_item(BenchmarkItem(**payload), _answer({**reference, "value": actual}))
    assert result["scored"] is True and result["value_correct"] is result["correct"] is False


@pytest.mark.parametrize("target", [1.0, -1.0, 3.6, 7e-15])
def test_zero_tolerance_requires_exact_value_even_one_ulp_away(target):
    payload = _item().model_dump()
    payload["expected_record"]["value"] = target
    payload["tolerance"] = 0
    item = BenchmarkItem(**payload)
    assert score_item(item, _answer(_record(value=target)))["value_correct"] is True
    for direction in (math.inf, -math.inf):
        actual = math.nextafter(target, direction)
        assert score_item(item, _answer(_record(value=actual)))["value_correct"] is False
