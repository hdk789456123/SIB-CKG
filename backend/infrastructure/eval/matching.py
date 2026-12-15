"""Align predicted measurement records with gold records (plan v2, R0).

Matching rules (documented in ``data/gold/annotation_guideline.md`` §6):

* candidates must share ``paper_id`` and ``property``;
* values must agree within a relative tolerance (default 1%);
* in **strict** mode the materials must also agree: equal compositions when both
  formulas parse, otherwise equal normalized mentions (or one containing the other);
  a gold record without any material is treated as material-agnostic;
* in **relaxed** mode the material is ignored (diagnoses "right number, wrong material");
* assignment is one-to-one and greedy by ascending value error, then by material evidence.

Conditions are *not* part of the match key; they are scored separately on matched pairs
so that "right value, wrong condition" errors stay visible instead of becoming FP + FN.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from backend.infrastructure.graph.formula import compositions_equivalent, parse_formula
from backend.infrastructure.ingestion.llm_extraction.schemas import (
    CONDITION_FIELDS,
    MeasurementRecord,
)
from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

MatchMode = Literal["strict", "relaxed"]

DEFAULT_VALUE_TOLERANCE = 0.01
DEFAULT_CONDITION_TOLERANCE = 0.01


@dataclass(frozen=True)
class MatchedPair:
    gold: MeasurementRecord
    pred: MeasurementRecord
    value_error: float


@dataclass(frozen=True)
class MatchResult:
    pairs: list[MatchedPair]
    unmatched_gold: list[MeasurementRecord]
    unmatched_pred: list[MeasurementRecord]


def relative_error(expected: float, actual: float) -> float:
    if expected == actual:
        return 0.0
    scale = max(abs(expected), abs(actual))
    return abs(expected - actual) / scale if scale else float("inf")


def values_match(expected: float, actual: float, *, tolerance: float = DEFAULT_VALUE_TOLERANCE) -> bool:
    return relative_error(expected, actual) <= tolerance


_PIPE_RUN = re.compile(r"[|‖∥]+")


def normalize_mention(text: str) -> str:
    normalized = normalize_scientific_text(text or "").lower()
    # Full-cell separators are typed as "||" but rendered as "‖"/"∥" in papers;
    # collapse all forms so the same cell is not split into FP + FN by typography.
    normalized = _PIPE_RUN.sub("|", normalized)
    return re.sub(r"[\s${}_^\-–()\[\]]", "", normalized)


def _material_key(record: MeasurementRecord) -> tuple[dict[str, float] | None, str]:
    composition = None
    for candidate in (record.formula, record.material_mention):
        if candidate:
            parsed = parse_formula(candidate)
            if parsed is not None:
                composition = parsed.composition
                break
    return composition, normalize_mention(record.material_mention or record.formula or "")


_VARIANT_SUFFIX = re.compile(r"(\d+)$")


def _split_variant(mention: str) -> tuple[str, str]:
    """Split a normalized mention into (base, trailing digits).

    ``nfm@clp1`` -> ``("nfm@clp", "1")``; ``nfm@clp`` -> ``("nfm@clp", "")``.
    """
    match = _VARIANT_SUFFIX.search(mention)
    if match is None:
        return mention, ""
    return mention[: match.start()], match.group(1)


def _mentions_compatible(gold_mention: str, pred_mention: str) -> bool:
    if gold_mention == pred_mention:
        return True
    gold_base, gold_suffix = _split_variant(gold_mention)
    pred_base, pred_suffix = _split_variant(pred_mention)
    # Variant labels are different samples: NFM@CLP1 != NFM@CLP2, eta=0.75 != eta=1.
    if (gold_suffix or pred_suffix) and (gold_base, gold_suffix) != (pred_base, pred_suffix):
        return False
    return gold_base in pred_base or pred_base in gold_base


def materials_match(gold: MeasurementRecord, pred: MeasurementRecord) -> bool:
    gold_composition, gold_mention = _material_key(gold)
    if gold_composition is None and not gold_mention:
        return True  # gold did not commit to a material
    pred_composition, pred_mention = _material_key(pred)
    if gold_composition is not None and pred_composition is not None:
        return compositions_equivalent(gold_composition, pred_composition)
    if gold_mention and pred_mention:
        return _mentions_compatible(gold_mention, pred_mention)
    return False


def match_records(
    gold: list[MeasurementRecord],
    pred: list[MeasurementRecord],
    *,
    mode: MatchMode = "strict",
    value_tolerance: float = DEFAULT_VALUE_TOLERANCE,
) -> MatchResult:
    gold_groups: dict[tuple[str, str], list[int]] = defaultdict(list)
    for index, record in enumerate(gold):
        gold_groups[(record.paper_id, record.property)].append(index)

    candidates: list[tuple[float, int, int, int]] = []
    for pred_index, record in enumerate(pred):
        for gold_index in gold_groups.get((record.paper_id, record.property), []):
            gold_record = gold[gold_index]
            error = relative_error(gold_record.value, record.value)
            if error > value_tolerance:
                continue
            material_ok = materials_match(gold_record, record)
            if mode == "strict" and not material_ok:
                continue
            # Tie-break: prefer pairs whose materials agree, then more agreeing conditions.
            condition_agreement = sum(
                condition_matches(field, getattr(gold_record, field), getattr(record, field))
                for field in CONDITION_FIELDS
            )
            candidates.append(
                (error, 0 if material_ok else 1, -condition_agreement, pred_index, gold_index)
            )

    candidates.sort()
    used_gold: set[int] = set()
    used_pred: set[int] = set()
    pairs: list[MatchedPair] = []
    for error, _material_rank, _condition_rank, pred_index, gold_index in candidates:
        if gold_index in used_gold or pred_index in used_pred:
            continue
        used_gold.add(gold_index)
        used_pred.add(pred_index)
        pairs.append(MatchedPair(gold=gold[gold_index], pred=pred[pred_index], value_error=error))

    return MatchResult(
        pairs=pairs,
        unmatched_gold=[record for index, record in enumerate(gold) if index not in used_gold],
        unmatched_pred=[record for index, record in enumerate(pred) if index not in used_pred],
    )


def condition_matches(
    field: str,
    expected: float | int | None,
    actual: float | int | None,
    *,
    tolerance: float = DEFAULT_CONDITION_TOLERANCE,
) -> bool:
    """Both missing counts as agreement; ``cycle_number`` must match exactly."""
    if expected is None and actual is None:
        return True
    if expected is None or actual is None:
        return False
    if field == "cycle_number":
        return int(expected) == int(actual)
    return values_match(float(expected), float(actual), tolerance=tolerance)
