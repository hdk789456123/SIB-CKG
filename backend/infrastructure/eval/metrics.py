"""Extraction metrics: precision / recall / F1, per-property breakdown, condition accuracy
and paper-level bootstrap confidence intervals (plan v2, R0)."""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import asdict, dataclass

from backend.infrastructure.eval.matching import (
    MatchMode,
    MatchResult,
    condition_matches,
    match_records,
    normalize_mention,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CONDITION_FIELDS,
    MeasurementRecord,
)


@dataclass(frozen=True)
class PRF:
    tp: int
    fp: int
    fn: int

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    def as_dict(self) -> dict[str, float | int]:
        return {
            **asdict(self),
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "f1": round(self.f1, 4),
        }


def prf_from_match(result: MatchResult) -> PRF:
    return PRF(tp=len(result.pairs), fp=len(result.unmatched_pred), fn=len(result.unmatched_gold))


def per_property(result: MatchResult) -> dict[str, PRF]:
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for pair in result.pairs:
        counts[pair.gold.property][0] += 1
    for record in result.unmatched_pred:
        counts[record.property][1] += 1
    for record in result.unmatched_gold:
        counts[record.property][2] += 1
    return {name: PRF(*values) for name, values in sorted(counts.items())}


def dedupe_predictions(records: list[MeasurementRecord]) -> list[MeasurementRecord]:
    """Collapse repeated extractions of the same fact, keeping the first occurrence.

    The key carries the sample: two samples legitimately share a value (NLCR-Ar and
    NLCR-Air both at 110 mAh/g), so dropping the mention would fold real rows. Conditions
    other than the cycle are left out on purpose — "found this value, right or wrong
    conditions" is the question the deduplicated projection answers.
    """
    seen: set[tuple[object, ...]] = set()
    kept: list[MeasurementRecord] = []
    for record in records:
        key = (
            record.paper_id,
            record.property,
            round(float(record.value), 6),
            record.cycle_number,
            normalize_mention(record.material_mention),
        )
        if key in seen:
            continue
        seen.add(key)
        kept.append(record)
    return kept


COMBINED_MENTION_MARKERS = (" and ", "、")


def is_combined_mention(text: str) -> bool:
    """True for labels the paper itself writes for several samples ("gamma=0.25 and 0.5").

    Those rows are annotated once by rule (guideline §6.3) but the extractor cannot be
    expected to reproduce the grouping, so they are scored in their own bucket.
    """
    lowered = (text or "").lower()
    return any(marker in lowered for marker in COMBINED_MENTION_MARKERS)


def per_family_breakdown(
    result: MatchResult, paper_family: dict[str, str]
) -> dict[str, PRF]:
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    family_of = lambda paper_id: paper_family.get(paper_id, "unknown")  # noqa: E731
    for pair in result.pairs:
        counts[family_of(pair.gold.paper_id)][0] += 1
    for record in result.unmatched_pred:
        counts[family_of(record.paper_id)][1] += 1
    for record in result.unmatched_gold:
        counts[family_of(record.paper_id)][2] += 1
    return {name: PRF(*values) for name, values in sorted(counts.items())}


def condition_accuracy(result: MatchResult) -> dict[str, float | int]:
    """Per-field agreement on matched pairs, plus the share of pairs with all fields right.

    ``*_stated`` counts how many matched gold records actually state that condition, so a
    high accuracy on a rarely stated field is not over-interpreted.
    """
    total = len(result.pairs)
    summary: dict[str, float | int] = {"matched_pairs": total}
    if not total:
        return summary
    all_correct = 0
    for pair in result.pairs:
        if all(
            condition_matches(field, getattr(pair.gold, field), getattr(pair.pred, field))
            for field in CONDITION_FIELDS
        ):
            all_correct += 1
    summary["all_conditions_correct"] = round(all_correct / total, 4)
    for field in CONDITION_FIELDS:
        stated = [pair for pair in result.pairs if getattr(pair.gold, field) is not None]
        correct = sum(
            condition_matches(field, getattr(pair.gold, field), getattr(pair.pred, field))
            for pair in result.pairs
        )
        stated_correct = sum(
            condition_matches(field, getattr(pair.gold, field), getattr(pair.pred, field))
            for pair in stated
        )
        summary[f"{field}_accuracy"] = round(correct / total, 4)
        summary[f"{field}_stated"] = len(stated)
        summary[f"{field}_accuracy_when_stated"] = (
            round(stated_correct / len(stated), 4) if stated else 0.0
        )
    return summary


def bootstrap_f1(
    gold: list[MeasurementRecord],
    pred: list[MeasurementRecord],
    *,
    mode: MatchMode = "strict",
    iterations: int = 1000,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, float]:
    """Paper-level bootstrap CI for micro P / R / F1 (papers are the sampling unit)."""
    papers = sorted({record.paper_id for record in gold} | {record.paper_id for record in pred})
    if not papers:
        return {}
    per_paper: dict[str, PRF] = {}
    for paper in papers:
        result = match_records(
            [r for r in gold if r.paper_id == paper],
            [r for r in pred if r.paper_id == paper],
            mode=mode,
        )
        per_paper[paper] = prf_from_match(result)

    rng = random.Random(seed)
    samples: dict[str, list[float]] = {"precision": [], "recall": [], "f1": []}
    for _ in range(iterations):
        tp = fp = fn = 0
        for paper in (rng.choice(papers) for _ in papers):
            counts = per_paper[paper]
            tp, fp, fn = tp + counts.tp, fp + counts.fp, fn + counts.fn
        prf = PRF(tp, fp, fn)
        samples["precision"].append(prf.precision)
        samples["recall"].append(prf.recall)
        samples["f1"].append(prf.f1)

    low_index = int(iterations * alpha / 2)
    high_index = int(iterations * (1 - alpha / 2)) - 1
    interval: dict[str, float] = {}
    for name, values in samples.items():
        values.sort()
        interval[f"{name}_ci_low"] = round(values[low_index], 4)
        interval[f"{name}_ci_high"] = round(values[high_index], 4)
    return interval


def _score_modes(
    gold: list[MeasurementRecord],
    pred: list[MeasurementRecord],
    *,
    paper_family: dict[str, str] | None,
    bootstrap_iterations: int,
) -> dict[str, object]:
    block: dict[str, object] = {}
    for mode in ("strict", "relaxed"):
        result = match_records(gold, pred, mode=mode)
        entry: dict[str, object] = {
            "micro": prf_from_match(result).as_dict(),
            "per_property": {
                name: prf.as_dict() for name, prf in per_property(result).items()
            },
            "conditions": condition_accuracy(result),
        }
        if paper_family:
            entry["per_family"] = {
                name: prf.as_dict()
                for name, prf in per_family_breakdown(result, paper_family).items()
            }
        if bootstrap_iterations:
            entry["bootstrap_95ci"] = bootstrap_f1(
                gold, pred, mode=mode, iterations=bootstrap_iterations
            )
        block[mode] = entry
    return block


def evaluate_measurements(
    gold: list[MeasurementRecord],
    pred: list[MeasurementRecord],
    *,
    bootstrap_iterations: int = 1000,
    paper_family: dict[str, str] | None = None,
    exclude_combined: bool = True,
    dedup_projection: bool = True,
) -> dict[str, object]:
    """Full report: strict and relaxed micro scores, per-property scores, conditions, CIs.

    ``exclude_combined`` moves gold rows whose label covers several samples into their own
    bucket so the main P/R/F1 is not decided by annotation style; ``dedup_projection`` adds
    a second view in which repeated extractions of one fact are folded first.
    """
    if exclude_combined:
        main_gold = [r for r in gold if not is_combined_mention(r.material_mention)]
        combined_gold = [r for r in gold if is_combined_mention(r.material_mention)]
    else:
        main_gold, combined_gold = list(gold), []

    report: dict[str, object] = {
        "n_gold": len(gold),
        "n_pred": len(pred),
        "n_papers": len({record.paper_id for record in gold}),
    }
    combined: dict[str, object] = {
        "gold_total": len(combined_gold),
        "excluded": exclude_combined,
    }
    if combined_gold:
        hits = match_records(combined_gold, pred, mode="strict")
        combined["matched"] = len(hits.pairs)
        combined["hit_rate"] = round(len(hits.pairs) / len(combined_gold), 4)
    report["combined"] = combined

    report.update(
        _score_modes(
            main_gold,
            pred,
            paper_family=paper_family,
            bootstrap_iterations=bootstrap_iterations,
        )
    )
    if dedup_projection:
        deduped = dedupe_predictions(pred)
        report["dedup"] = {
            "n_pred": len(deduped),
            **_score_modes(
                main_gold,
                deduped,
                paper_family=paper_family,
                bootstrap_iterations=bootstrap_iterations,
            ),
        }
    return report
