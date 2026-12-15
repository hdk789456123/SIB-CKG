"""Opt-in, deterministic scoring of one explicitly conditioned numeric record.

This contract checks the association asserted in a structured answer. It does not infer
aliases, convert units, judge source evidence, or certify the reference scientifically.
"""

from __future__ import annotations

import json
import math
import re
import sys
from typing import Any

from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CANONICAL_UNITS,
    CONDITION_FIELDS,
)

CONDITION_SCORING_VERSION = "explicit_numeric_record_v1"
_RECORD_KEYS = {"material", "property", "value", "unit", "conditions"}
_CONDITION_REL_TOL = 8 * sys.float_info.epsilon


def strict_json_object(text: str) -> tuple[dict[str, Any] | None, str | None]:
    """Read one object, optionally fenced, rejecting duplicate keys and non-finite numbers."""
    source = (text or "").strip()
    fenced = re.fullmatch(r"```(?:json)?\s*\n?(.*?)\n?```", source, re.IGNORECASE | re.DOTALL)
    if fenced:
        source = fenced.group(1).strip()

    class DuplicateKey(ValueError):
        pass

    class NonFinite(ValueError):
        pass

    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result = {}
        for key, value in pairs:
            if key in result:
                raise DuplicateKey(key)
            result[key] = value
        return result

    def reject_constant(value: str) -> Any:
        raise NonFinite(value)

    def tree_error(value: Any) -> str | None:
        pending = [(value, 0)]
        while pending:
            current, depth = pending.pop()
            if depth > 64:
                return "json_too_deep"
            if isinstance(current, float) and not math.isfinite(current):
                return "non_finite_json_number"
            children = current.values() if isinstance(current, dict) else current if isinstance(current, list) else ()
            pending.extend((child, depth + 1) for child in children)
        return None

    try:
        payload = json.loads(source, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except DuplicateKey:
        return None, "duplicate_json_key"
    except NonFinite:
        return None, "non_finite_json_number"
    except RecursionError:
        return None, "json_too_deep"
    except (ValueError, TypeError):
        return None, "answer_not_unambiguous_json"
    if error := tree_error(payload):
        return None, error
    if not isinstance(payload, dict):
        return None, "wrong_json_payload_schema"
    return payload, None


def _finite_number(value: Any) -> bool:
    try:
        return type(value) in {int, float} and math.isfinite(value)
    except OverflowError:
        return False


def _unit(value: str) -> str:
    """Normalize only enumerated typography, preserving every SI prefix's case."""
    text = value.strip()
    wrappers = re.compile(r"\\(?:mathrm|textrm|text)\s*\{([^{}]*)\}")
    while wrappers.search(text):
        text = wrappers.sub(r"\1", text)
    text = text.translate(str.maketrans({"⁻": "-", "−": "-", "¹": "1", "²": "2"}))
    text = re.sub(r"</?(?:sup|sub)>", "", text)
    text = re.sub(r"\\[,;! ]", "", text)
    text = re.sub(r"\s+", "", text)
    for marker in ("$", "{", "}", "^", "·", "⋅"):
        text = text.replace(marker, "")
    equivalents = {
        "mAh/g": "mAh/g", "mAhg-1": "mAh/g",
        "Wh/kg": "Wh/kg", "Whkg-1": "Wh/kg",
        "cm2/s": "cm2/s", "cm2s-1": "cm2/s",
        "V": "V", "%": "%", r"\%": "%", "percent": "%", "per cent": "%",
    }
    return equivalents.get(text, text)


def _record(value: Any, *, reference: bool) -> tuple[dict[str, Any] | None, str | None]:
    if not isinstance(value, dict) or set(value) != _RECORD_KEYS:
        return None, "wrong_record_schema"
    if not isinstance(value["material"], str) or not value["material"].strip():
        return None, "material_must_be_nonempty_string"
    if not isinstance(value["property"], str) or value["property"] not in CANONICAL_UNITS:
        return None, "unknown_property"
    if not isinstance(value["unit"], str) or not value["unit"].strip():
        return None, "unit_must_be_nonempty_string"
    if not _finite_number(value["value"]):
        return None, "value_must_be_finite_number"
    conditions = value["conditions"]
    if not isinstance(conditions, dict) or not conditions or set(conditions) - set(CONDITION_FIELDS):
        return None, "conditions_must_be_explicit_known_fields"
    for name, number in conditions.items():
        if not _finite_number(number):
            return None, f"condition_{name}_must_be_finite_number"
        if name == "cycle_number" and (number < 0 or int(number) != number):
            return None, "cycle_number_must_be_nonnegative_integer"
        if name in {"c_rate", "current_density_mA_g"} and number <= 0:
            return None, f"condition_{name}_must_be_positive"
    if ({"voltage_low_V", "voltage_high_V"} <= set(conditions)
            and conditions["voltage_low_V"] > conditions["voltage_high_V"]):
        return None, "voltage_bounds_reversed"
    if reference and _unit(value["unit"]) != CANONICAL_UNITS[value["property"]]:
        return None, "property_unit_mismatch"
    return {
        **value, "material": " ".join(value["material"].split()), "unit": _unit(value["unit"]),
        "conditions": dict(conditions),
    }, None


def validate_numeric_reference(item: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Validate an opt-in reference before interpreting a system answer.

    Accepts a BenchmarkItem-like object without importing qa_eval (avoids a cycle).
    """
    if getattr(item, "answer_format", None) != "numeric_record":
        return None, "answer_format_mismatch"
    if getattr(item, "category", None) != "numeric":
        return None, "category_must_be_numeric"
    if getattr(item, "answerable", None) is not True:
        return None, "must_be_answerable"
    tolerance = getattr(item, "tolerance", None)
    if not _finite_number(tolerance) or not 0 <= tolerance <= 1:
        return None, "invalid_tolerance"
    record, error = _record(getattr(item, "expected_record", None), reference=True)
    if error:
        return None, error
    assert record is not None
    legacy_value = getattr(item, "expected_value", None)
    if legacy_value is not None and (not _finite_number(legacy_value) or legacy_value != record["value"]):
        return None, "legacy_value_conflict"
    legacy_unit = getattr(item, "expected_unit", None)
    if legacy_unit is not None and (not isinstance(legacy_unit, str) or _unit(legacy_unit) != record["unit"]):
        return None, "legacy_unit_conflict"
    return record, None


def _value_matches(actual: float, target: float, tolerance: float) -> bool:
    if target == 0 or tolerance == 0:
        return actual == target
    # The interval is the reference-denominator criterion |actual-target| <=
    # |target|*tolerance. Comparing its bounds avoids cancellation when a decimal
    # boundary such as 1.02 is represented just above a 2% relative error. Permit
    # one outward ULP for rounding each computed boundary, never a fixed epsilon.
    width = abs(target) * tolerance
    lower, upper = target - width, target + width
    if lower != target:
        lower = math.nextafter(lower, -math.inf)
    if upper != target:
        upper = math.nextafter(upper, math.inf)
    return lower <= actual <= upper


def numeric_record_scores(item: Any, answer: str, *, refused: bool = False) -> dict[str, Any]:
    scores: dict[str, Any] = {
        "numeric_record_eligible": True, "numeric_record_scored": False, "record_parsed": False,
        "reference_valid": False, "scored": False, "correct": False, "conditions_checked": False,
        "condition_semantic_scoring": CONDITION_SCORING_VERSION, "refused": False,
    }
    expected, error = validate_numeric_reference(item)
    if error:
        return {**scores, "unscored_reason": f"reference_{error}"}
    scores["reference_valid"] = True
    payload, error = strict_json_object(answer)
    # A refusal hint from a free-text detector must not reinterpret a sample label
    # inside JSON. JSON-looking invalid replies are schema/parse failures, too.
    structured = (answer or "").lstrip().startswith(("{", "[", '"', "```"))
    if error and refused and not structured:
        return {**scores, "refused": True, "unscored_reason": "refusal"}
    if error:
        return {**scores, "unscored_reason": error}
    if payload is None or set(payload) != {"record"}:
        return {**scores, "unscored_reason": "wrong_json_payload_schema"}
    actual, error = _record(payload["record"], reference=False)
    if error:
        return {**scores, "unscored_reason": error}
    assert actual is not None and expected is not None
    value_correct = _value_matches(actual["value"], expected["value"], item.tolerance)
    conditions_correct = set(actual["conditions"]) == set(expected["conditions"]) and all(
        actual["conditions"][key] == number if key == "cycle_number" else math.isclose(
            actual["conditions"][key], number, rel_tol=_CONDITION_REL_TOL, abs_tol=0.0,
        )
        for key, number in expected["conditions"].items()
    )
    components = {
        "value_correct": value_correct, "unit_correct": actual["unit"] == expected["unit"],
        "property_correct": actual["property"] == expected["property"],
        "material_correct": actual["material"] == expected["material"],
        "conditions_correct": conditions_correct,
    }
    return {
        **scores, **components, "correct": all(components.values()), "scored": True,
        "numeric_record_scored": True, "record_parsed": True, "reference_valid": True,
        "conditions_checked": True, "unit_checked": True, "unscored_reason": None,
    }
