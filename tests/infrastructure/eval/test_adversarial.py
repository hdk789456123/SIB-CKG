from __future__ import annotations

from backend.infrastructure.eval.adversarial import make_unanswerable_items, perturb_formula
from backend.infrastructure.graph.formula import canonical_formula


def test_perturbations_parse_and_differ_from_the_source() -> None:
    source = canonical_formula("Na0.67Ni0.33Mn0.67O2")
    variants = perturb_formula("Na0.67Ni0.33Mn0.67O2")
    assert variants
    for variant in variants:
        assert canonical_formula(variant) is not None
        assert canonical_formula(variant) != source


def test_generated_items_avoid_known_formulas() -> None:
    known = {
        canonical_formula("Na0.67Ni0.33Mn0.67O2"),
        canonical_formula("Na0.67Ni0.33Fe0.17Mn0.5O2"),
    }
    items = make_unanswerable_items(["Na0.67Ni0.33Mn0.67O2"], known, n=4, seed=0)
    assert len(items) == 4
    assert len({item.id for item in items}) == 4
    for item in items:
        assert item.category == "unanswerable"
        assert item.answerable is False
        assert item.expected_items, "the fabricated formula must be recorded on the item"
        assert canonical_formula(item.expected_items[0]) not in known


def test_no_candidates_without_transition_metal() -> None:
    assert make_unanswerable_items(["NaCl"], set(), n=2) == []
