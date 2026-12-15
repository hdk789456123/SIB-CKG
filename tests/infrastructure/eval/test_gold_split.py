from __future__ import annotations

import random

from scripts.select_gold_papers import choose_dev


def _chosen(n: int = 10) -> list[dict[str, object]]:
    return [{"paper_id": f"P{index:03d}"} for index in range(n)]


def test_random_split_is_reproducible() -> None:
    first = choose_dev(_chosen(), 3, random.Random(1), strategy="random")
    second = choose_dev(_chosen(), 3, random.Random(1), strategy="random")
    assert first == second
    assert len(first) == 3


def test_uncertainty_split_picks_lowest_confidence() -> None:
    chosen = _chosen(3)
    picked = choose_dev(
        chosen,
        1,
        random.Random(0),
        strategy="uncertainty",
        uncertainty={"P000": 0.9, "P001": 0.1, "P002": 0.5},
    )
    assert picked == {"P001"}


def test_papers_without_confidence_are_treated_as_certain() -> None:
    chosen = _chosen(3)
    picked = choose_dev(chosen, 2, random.Random(0), strategy="uncertainty", uncertainty={"P001": 0.2})
    assert "P001" in picked
    assert len(picked) == 2
