from __future__ import annotations

import pytest

from backend.infrastructure.ingestion.text_normalization import (
    extract_numbers,
    normalize_scientific_text,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Real MinerU spellings observed in data/processed/mineru (P002, P061).
        ("114 mAh/g at 1000 mA ${ \\boldsymbol { g } } ^ { - 1 }$", "114 mAh/g at 1000 mA/g"),
        ("20 mA ${ \\mathbf g } ^ { - 1 }$", "20 mA/g"),
        ("1000 mA $g ^ { - 1 }$ (8C)", "1000 mA/g (8C)"),
        ("range $\\cot 1 . 5 \\ – 4 . 5 \\mathrm { V } ,$ x", "range 1.5-4.5V, x"),
        ("162 mAh g−1 at 0.1 C", "162 mAh/g at 0.1 C"),
        ("150 mA h g-1", "150 mAh/g"),
        ("150 mAh·g-1", "150 mAh/g"),
        ("1 A g-1", "1 A/g"),
        ("300 Wh kg-1", "300 Wh/kg"),
        (
            "$\\mathrm { N a } _ { 2 / 3 } \\mathrm { F e } _ { 1 / 2 } \\mathrm { M n } _ { 1 / 2 } \\mathrm { O } _ { 2 }$",
            "Na2/3Fe1/2Mn1/2O2",
        ),
        ("$9 5 0 ~ ^ { \\circ } \\mathrm { C }$", "950~°C"),
        ("92.1 \\% retention", "92.1 % retention"),
    ],
)
def test_normalize_scientific_text_handles_mineru_spellings(raw: str, expected: str) -> None:
    assert normalize_scientific_text(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("D = 10$^{-11}$ cm$^2$ s$^{-1}$", "D = 1e-11 cm2/s"),
        ("D = $2 . 5 \\times 1 0 ^ { - 1 1 }$ cm$^2$ s$^{-1}$", "D = 2.5e-11 cm2/s"),
        ("$3 . 1 \\times 10 ^ { - 12 }$", "3.1e-12"),
    ],
)
def test_scientific_notation_is_collapsed(raw: str, expected: str) -> None:
    assert normalize_scientific_text(raw) == expected


def test_digits_outside_math_are_not_merged() -> None:
    assert normalize_scientific_text("at 25 50 cycles") == "at 25 50 cycles"


def test_empty_input() -> None:
    assert normalize_scientific_text("") == ""


def test_extract_numbers_ignores_range_dash_as_sign() -> None:
    assert extract_numbers("1.5-4.5V") == [1.5, 4.5]


def test_extract_numbers_reads_scientific_notation() -> None:
    assert extract_numbers(normalize_scientific_text("D = 10$^{-11}$ cm$^2$ s$^{-1}$")) == [1e-11]
