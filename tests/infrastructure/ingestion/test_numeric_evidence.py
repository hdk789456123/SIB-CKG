from __future__ import annotations

from decimal import Decimal

import pytest

from backend.infrastructure.ingestion.numeric_evidence import parse_numeric_evidence


@pytest.mark.parametrize(
    ("text", "values", "unit", "kind"),
    [
        ("capacity of216 mAh/g", ("216",), "mAh/g", "scalar"),
        ("capacity of216mAh/g", ("216",), "mAh/g", "scalar"),
        ("retention of75%", ("75",), "%", "scalar"),
        ("capacity retention of75%", ("75",), "%", "scalar"),
        ("voltage of3.4 V", ("3.4",), "V", "scalar"),
        ("energy density of395 Wh/kg", ("395",), "Wh/kg", "scalar"),
        ("150 mA h g-1 at a rate", ("150",), "mAh/g", "scalar"),
        ("150 mAh g<sup>-1</sup>", ("150",), "mAh/g", "scalar"),
        ("0.216 Ah/g", ("0.216",), "Ah/g", "scalar"),
        ("from 1.5-4.5 V", ("1.5", "4.5"), "V", "range"),
        ("from 1.5 V to 4.5 V", ("1.5", "4.5"), "V", "range"),
        ("from 1.5 V - 4.5 V", ("1.5", "4.5"), "V", "range"),
        ("from 1.5 V – 4.5 V", ("1.5", "4.5"), "V", "range"),
        ("from 1.5 V ~ 4.5 V", ("1.5", "4.5"), "V", "range"),
        ("5.77×10- 12to4.43e-10cm2s-1", ("5.77e-12", "4.43e-10"), "cm2/s", "range"),
        ("7e-10-2×10-12 cm2/s", ("7e-10", "2e-12"), "cm2/s", "range"),
        ("9.33 × 10^{-11} cm2/s", ("9.33e-11",), "cm2/s", "scalar"),
        ("9.33 × 10<sup>-11</sup> cm2/s", ("9.33e-11",), "cm2/s", "scalar"),
        ("9.33 e-11 cm2/s", ("9.33e-11",), "cm2/s", "scalar"),
        ("-40 °C", ("-40",), "°C", "scalar"),
        ("25 mA/g", ("25",), "mA/g", "scalar"),
        ("at 0.1 C", ("0.1",), "C", "scalar"),
    ],
)
def test_quantities_keep_units_values_and_exact_source_spans(text, values, unit, kind) -> None:
    result = parse_numeric_evidence(text)
    assert len(result) == 1
    quantity = result[0]
    assert quantity.unit == unit
    assert quantity.kind == kind
    assert tuple(token.value for token in quantity.numbers) == tuple(Decimal(value) for value in values)
    assert text[quantity.start:quantity.end] == quantity.raw
    for token in quantity.numbers:
        assert text[token.start:token.end] == token.raw


@pytest.mark.parametrize(
    "text",
    [
        "Na0.67Ni0.33MnO2", "P1807", "CR2016", "Na216 mAh/g", "proof216 mAh/g",
        "sample-of75%", "Na2to75%", "sample-capacity of216 mAh/g", "at216 mAh/g",
        "Ni225AlF83.4%", "retention of75mAh/g", "capacity of216mah/g",
        "capacity of216MAh/g", "capacity of216mAh/g2", "capacity of216mAh/g.5",
        "5.77×10- 12to4.43e-10cm2s-10", "1e-101e-9cm2s-1",
        "Na5.77×10- 12to4.43e-10cm2s-1", "1.3 x 10<sup>-</sup> 12cm2s-1",
        "150 mAh g<sup>-</sup>", "150 mAh g-10", "1e-999 cm2/s", "1e999 cm2/s",
        "1e-400to2e-400cm2/s", "", "150", "material 216 without a unit",
        "1,000 mAh/g", "0,5 mAh/g", "1/2 mAh/g", "1:2 mAh/g",
        "150 ± 5 mAh/g", "capacity ≥ 150 mAh/g", "~150 mAh/g",
        "approximately 2.94×10-10cm2/s", "about 150 mAh/g", "at least 75%",
        "between 4 and 6 mAh/g", "up to 150 mAh/g",
        "0.1 Ah/g to 200 mAh/g",
        "150 mAh/g ± 5 mAh/g", "150 mAh/g +/- 5 mAh/g",
        "150 mAh/g·cm2", "150 mAh/g.s", "150 mAh/g*cm2",
        "0.1 Ah/g - 200 mAh/g", "1 V to 2 V to 3 V",
    ],
)
def test_ambiguous_or_unsupported_text_is_not_promoted_to_quantity(text: str) -> None:
    assert parse_numeric_evidence(text) == []


def test_adjacent_number_is_not_concatenated_to_scientific_exponent() -> None:
    result = parse_numeric_evidence("5.77×10-12 20 cm2/s")
    assert [token.value for quantity in result for token in quantity.numbers] == [Decimal("20")]


def test_scalar_and_range_roles_are_distinct() -> None:
    result = parse_numeric_evidence("4.02e-13 to 2.84e-10cm2s-1 and 5.77×10- 12to4.43e-10cm2s-1")
    assert len(result) == 2
    assert all(item.kind == "range" for item in result)
    assert all([token.role for token in item.numbers] == ["first_endpoint", "second_endpoint"] for item in result)
