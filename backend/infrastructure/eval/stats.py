"""Statistics for system comparison (plan v2, R5): bootstrap CI and exact McNemar test."""

from __future__ import annotations

import random
from collections.abc import Sequence

from scipy.stats import binomtest


def bootstrap_mean_ci(
    values: Sequence[float], *, iterations: int = 2000, seed: int = 42, alpha: float = 0.05
) -> tuple[float, float, float]:
    """(mean, low, high) with the question as the resampling unit."""
    if not values:
        return 0.0, 0.0, 0.0
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(iterations))
    return sum(values) / n, means[int(iterations * alpha / 2)], means[int(iterations * (1 - alpha / 2)) - 1]


def mcnemar_exact(a_correct: Sequence[bool], b_correct: Sequence[bool]) -> dict[str, float | int]:
    """Paired comparison of two systems on the same questions (two-sided exact p-value)."""
    if len(a_correct) != len(b_correct):
        raise ValueError("systems must be evaluated on the same questions")
    only_a = sum(1 for a, b in zip(a_correct, b_correct, strict=True) if a and not b)
    only_b = sum(1 for a, b in zip(a_correct, b_correct, strict=True) if b and not a)
    discordant = only_a + only_b
    p_value = 1.0 if discordant == 0 else float(binomtest(only_a, discordant, 0.5).pvalue)
    return {"only_a": only_a, "only_b": only_b, "discordant": discordant, "p_value": p_value}


def paired_bootstrap_diff(
    a: Sequence[float], b: Sequence[float], *, iterations: int = 2000, seed: int = 42
) -> tuple[float, float, float]:
    """Mean difference (a - b) with a 95% paired-bootstrap interval."""
    if len(a) != len(b):
        raise ValueError("systems must be evaluated on the same questions")
    return bootstrap_mean_ci([x - y for x, y in zip(a, b, strict=True)], iterations=iterations, seed=seed)
