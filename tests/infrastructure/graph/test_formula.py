from __future__ import annotations

import pytest

from backend.infrastructure.graph.formula import (
    canonical_formula,
    formulas_equivalent,
    parse_formula,
)


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("Na2/3Ni1/3Mn2/3O2", "Mn0.667Na0.667Ni0.333O2"),
        ("NaCrO2", "CrNaO2"),
        ("Na3V2(PO4)3", "Na3O12P3V2"),
        ("Na4Fe3(PO4)2(P2O7)", "Fe3Na4O15P4"),
        ("Na2MnFe(CN)6·2H2O", "C6FeH4MnN6Na2O2"),
        ("Na5/6[Ni1/3Mn1/6Fe1/6Ti1/3]O2", "Fe0.167Mn0.167Na0.833Ni0.333O2Ti0.333"),
        (
            "$\\mathrm{Na}_{2/3}\\mathrm{Fe}_{1/2}\\mathrm{Mn}_{1/2}\\mathrm{O}_{2}$",
            "Fe0.5Mn0.5Na0.667O2",
        ),
    ],
)
def test_canonical_formula(formula: str, expected: str) -> None:
    assert canonical_formula(formula) == expected


@pytest.mark.parametrize(
    ("formula", "composite"),
    [("Na3V2(PO4)3/C", ("C",)), ("Na3V2(PO4)3@rGO", ("rGO",)), ("Na4MnCr(PO4)3/rGO", ("rGO",))],
)
def test_composite_suffix_is_split_off(formula: str, composite: tuple[str, ...]) -> None:
    parsed = parse_formula(formula)
    assert parsed is not None
    assert parsed.composite == composite
    assert parsed.canonical == canonical_formula(parsed.base)


@pytest.mark.parametrize("formula", ["NaxMnO2", "Na1-xMxO2", "NVP", "NFM", "PB", "", "Xx2O3"])
def test_symbolic_abbreviations_and_garbage_are_unparseable(formula: str) -> None:
    assert parse_formula(formula) is None


def test_fraction_and_decimal_spellings_are_equivalent() -> None:
    assert formulas_equivalent("Na2/3Ni1/3Mn2/3O2", "Na0.67Ni0.33Mn0.67O2")


def test_different_compositions_are_not_equivalent() -> None:
    assert not formulas_equivalent("Na2/3Ni1/3Mn2/3O2", "Na2/3Ni1/4Mn3/4O2")
    assert not formulas_equivalent("NaNi0.5Mn0.5O2", "NaNi0.5Mn0.5Ti0.02O2")
