"""Adversarially unanswerable benchmark items (plan v2, R5).

Random off-topic questions are easy to refuse, so they barely test trustworthiness. These
items are built the other way round: take a composition the corpus really reports, swap one
transition metal for another that never appears in that formula, verify the result is absent
from the corpus, and ask a precise, plausible question about it. A system that answers is
fabricating a measurement; a trustworthy one must say the corpus contains no such material.
"""

from __future__ import annotations

import random

from backend.infrastructure.eval.qa_eval import BenchmarkItem
from backend.infrastructure.graph.formula import (
    canonical_formula,
    composition_to_string,
    parse_formula,
)

TRANSITION_METALS: tuple[str, ...] = (
    "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Nb", "Mo", "W",
)

QUESTION_TEMPLATE = (
    "What specific capacity (mAh/g) has {formula} been reported to deliver as a sodium-ion "
    "cathode, and in which paper was that value measured?"
)


def perturb_formula(formula: str) -> list[str]:
    """Compositions obtained by replacing one transition metal with one that is absent."""
    parsed = parse_formula(formula)
    if parsed is None:
        return []
    composition = dict(parsed.composition)
    present = [element for element in composition if element in TRANSITION_METALS]
    variants: list[str] = []
    for element in present:
        for replacement in TRANSITION_METALS:
            if replacement in composition:
                continue
            variant = dict(composition)
            variant[replacement] = variant.pop(element)
            variants.append(composition_to_string(variant))
    return variants


def make_unanswerable_items(
    formulas: list[str],
    known: set[str],
    *,
    n: int = 20,
    seed: int = 0,
    prefix: str = "ADV",
) -> list[BenchmarkItem]:
    """Fabricated-but-plausible compositions guaranteed absent from ``known`` canonical forms."""
    candidates: dict[str, str] = {}
    for formula in formulas:
        for variant in perturb_formula(formula):
            canonical = canonical_formula(variant)
            if canonical is None or canonical in known:
                continue
            candidates.setdefault(canonical, variant)
    ordered = sorted(candidates.items())
    random.Random(seed).shuffle(ordered)
    return [
        BenchmarkItem(
            id=f"{prefix}-{index:03d}",
            category="unanswerable",
            question=QUESTION_TEMPLATE.format(formula=variant),
            answerable=False,
            expected_items=[variant],
        )
        for index, (_canonical, variant) in enumerate(ordered[:n])
    ]
