from __future__ import annotations

import math

import pytest

from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text
from backend.infrastructure.tools.graph_tool import GraphQueryTool, template_fallback


class Reader:
    def __init__(self):
        self.calls = []

    def read(self, cypher, parameters):
        self.calls.append(parameters)
        return []


@pytest.mark.parametrize("query", [
    "capacity > 150 mAh/g at -1 C",
    "capacity > 150 mAh/g at −1 C",
    "capacity > 150 mAh/g at -20 mA/g",
    "capacity > 150 mAh/g after -100 cycles",
    "capacity > 150 mAh/g between -2 and 4.3 V",
    "capacity > 150 mAh/g at 1e999 C",
    "capacity > 150 mAh/g at 1e999 mA/g",
    "capacity > 1e999 mAh/g at 1 C",
    "capacity > 150 mAh/g between 2 and 1e999 V",
    "capacity > 1e-999 mAh/g at 1 C",
    "capacity > 150 mAh/g at 1e-999 C",
    "capacity > 150 mAh/g at 1 ma/g",
    "capacity > 1 MAh/g at 1 C",
    "capacity > 1 mah/g at 1 C",
    "capacity > 1 mAH/g at 1 C",
    "energy density > 1 wh/kg at 1 C",
    "energy density > 1 WH/kg at 1 C",
    "average voltage > 1 v at 1 C",
    "capacity > 150 mAh/g at 1 c",
    "capacity > 150 mAh/g between 2v and 4.3v",
    "capacity > 150 mAh/g after 9223372036854775808 cycles",
    "capacity > 150 mAh/g at --1 C",
    "capacity > 150 mAh/g at ++1 C",
    "capacity > 1 Ah/g at 1 C",
    "capacity > 1 mAh/kg at 1 C",
    "capacity > 1 mAh/g/s at 1 C",
    "capacity > 1 mAh/gX at 1 C",
    "capacity > 1 mAh/g·s at 1 C",
    "capacity > 1 Wh/g at 1 C",
    "capacity > 150 mAh/g at 1 C/s",
    "capacity > 150 mAh/g at 1 mA/g/s",
])
def test_invalid_numeric_conditions_never_reach_graph_reader(query):
    reader = Reader()
    result = GraphQueryTool(None, reader).query(query)
    assert result.status == "unsupported"
    assert result.rows == [] and reader.calls == []


@pytest.mark.parametrize("query,expected", [
    ("capacity > 150 mAh/g at 1 C after 100 cycles", {"min_value": 150, "c_rate": 1, "cycle_number": 100}),
    ("capacity > +150 mAh/g at +1 C", {"min_value": 150, "c_rate": 1}),
    ("capacity > 150 mAh/g at 0 C", {"c_rate": 0}),
    ("capacity > 150 mAh/g between 0 and 4.3 V", {"voltage_low_V": 0, "voltage_high_V": 4.3}),
    ("energy density >= 500 Wh/kg at 1 C", {"min_value": 500, "min_value_inclusive": True}),
    ("diffusion coefficient > 1e-12 cm2/s", {"min_value": 1e-12}),
    ("average voltage > 3.4 V", {"min_value": 3.4}),
    ("capacity retention >= 80% after 100 cycles", {"min_value": 80, "cycle_number": 100}),
    ("capacity > 150 mAh/g after 9007199254740993 cycles", {"cycle_number": 9007199254740993}),
    ("capacity > 150 at 1 C", {"min_value": 150, "c_rate": 1}),
])
def test_supported_numbers_keep_their_value_sign_and_canonical_unit(query, expected):
    _, parameters = template_fallback(query)
    for name, value in expected.items():
        assert parameters[name] == value
    assert all(math.isfinite(value) for value in parameters.values() if type(value) is float)
    if "cycle_number" in expected:
        assert type(parameters["cycle_number"]) is int


@pytest.mark.parametrize("raw,legacy,strict", [
    ("1 MAh/g", "1 mAh/g", "1 MAh/g"),
    ("1 wh/kg", "1 Wh/kg", "1 wh/kg"),
    ("1 mA h g-1", "1 mAh/g", "1 mAh/g"),
    (r"1 mAh $g^{-1}$", "1 mAh/g", "1 mAh/g"),
    ("1 Wh kg−1", "1 Wh/kg", "1 Wh/kg"),
])
def test_strict_unit_normalization_is_opt_in_and_keeps_legacy_default(raw, legacy, strict):
    assert normalize_scientific_text(raw) == legacy
    assert normalize_scientific_text(raw, case_sensitive_units=True) == strict
