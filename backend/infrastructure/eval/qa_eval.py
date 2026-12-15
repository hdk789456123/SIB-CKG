"""Benchmark v2 scoring for the question-answering systems (plan v2, R5).

Answer forms: numeric quantities (value and supplied unit), legacy item recall, explicit
JSON sets (precision/recall/F1) and tied rankings (Kendall tau-b), rubric keywords,
publication citations, and refusals, plus citation precision / recall.
Scoring is deterministic: rubric coverage is a keyword proxy, not an LLM judgment.
Legacy numeric scoring does not verify material/condition associations or convert units.
The opt-in numeric_record contract checks one explicit material/property/value/unit/condition
record, without inferring aliases or converting units. Human calibration
is still required before a future LLM rubric judge can be used as a main metric.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from json import JSONDecodeError, loads
from typing import Any, Literal

from pydantic import BaseModel, Field, StrictBool, model_validator

from backend.infrastructure.eval.numeric_contract import numeric_record_scores
from backend.infrastructure.ingestion.text_normalization import (
    extract_numbers,
    normalize_scientific_text,
)

Category = Literal["numeric", "aggregate", "mechanism", "unanswerable", "multihop"]
SCORER_VERSION = "qa_numeric_record_v1"

_REFUSAL = re.compile(
    r"无法回答|没有(?:足够|相关)?(?:的)?(?:证据|数据|文献)|未找到|不在(?:知识库|语料)|"
    r"cannot (?:answer|be answered|find)|no (?:sufficient |relevant )?(?:evidence|data|information)|"
    r"not (?:found|available|covered|reported)|insufficient evidence|unable to (?:find|answer)",
    re.IGNORECASE,
)

_QUANTITY_NUMBER = (
    r"[-+]?\d+(?:\.\d+)?"
    r"(?:\s*[eE]\s*[-+]?\d+|\s*[×xX*]\s*"
    r"(?:\d+(?:\.\d+)?[eE][-+]?\d+|10\s*\^?\s*\{?\s*[-+]?\d+\s*\}?))?"
)


class BenchmarkItem(BaseModel):
    id: str
    category: Category
    question: str
    split: Literal["dev", "test"] = "test"
    # Retain boolean input instead of allowing float coercion to disguise a bad
    # structured reference. Legacy numeric arithmetic still treats it as before.
    expected_value: float | StrictBool | None = None
    expected_unit: str | None = None
    tolerance: float | StrictBool = 0.02
    expected_items: list[str] = Field(default_factory=list)
    # Structured contracts are opt-in; legacy candidate rows retain their historical scorer.
    answer_format: Literal["set", "rank", "numeric_record"] | None = None
    expected_record: dict[str, Any] | None = None
    # Rank levels from best to worst; entries in one level are tied.
    expected_ranking: list[list[str]] | None = None
    rubric: list[str] = Field(default_factory=list)
    expected_papers: list[str] = Field(default_factory=list)
    answerable: bool = True

    @model_validator(mode="before")
    @classmethod
    def _numeric_metadata_types(cls, value: Any) -> Any:
        if isinstance(value, dict) and value.get("answer_format") == "numeric_record":
            for name in ("tolerance", "expected_value"):
                if isinstance(value.get(name), str):
                    raise ValueError(f"invalid numeric metadata: {name} must be a JSON number")
        return value


def is_refusal(answer: str) -> bool:
    return bool(_REFUSAL.search(answer or ""))


def numeric_correct(
    answer: str, expected: float, *, tolerance: float = 0.02, unit: str | None = None,
) -> bool:
    """Match a quantity within tolerance, requiring its unit when one is supplied.

    With no unit, retain legacy any-number matching. With a unit, only a number directly
    followed by that normalized unit is eligible: a cycle count cannot satisfy a capacity
    answer. Equivalent written units are normalized, but unit conversions and the
    association with a material or test condition are outside this scorer's contract.
    """
    normalized = normalize_scientific_text(answer)
    expected_unit = normalize_scientific_text(unit or "").strip()
    if expected_unit:
        unit_pattern = r"\s*".join(re.escape(char) for char in expected_unit)
        if expected_unit == "%":
            unit_pattern = r"(?:%|percent\b|per\s+cent\b)"
        quantity = re.compile(
            rf"(?<![\w.])(?P<value>{_QUANTITY_NUMBER})[\s~]*"
            rf"{unit_pattern}(?![A-Za-z0-9/])", re.IGNORECASE,
        )
        # extract_numbers emits the whole scientific value after its component literals.
        # Select that final value so an exponent is never scored as the quantity itself.
        numbers = [
            values[-1]
            for match in quantity.finditer(normalized)
            if (values := extract_numbers(match.group("value")))
        ]
    else:
        numbers = extract_numbers(normalized)
    for number in numbers:
        scale = max(abs(number), abs(expected))
        if scale == 0 or abs(number - expected) / scale <= tolerance:
            return True
    return False


def _norm(item: str) -> str:
    return re.sub(r"[\s\-_()]", "", normalize_scientific_text(item).lower())


def _json_answer(answer: str, key: str) -> tuple[list[Any] | None, str | None]:
    """Parse one strict JSON object (optionally in one JSON code fence)."""
    text = (answer or "").strip()
    fenced = re.fullmatch(r"```(?:json)?\s*\n?(.*?)\n?```", text, flags=re.IGNORECASE | re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()

    class DuplicateKey(ValueError):
        pass

    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for name, value in pairs:
            if name in result:
                raise DuplicateKey(name)
            result[name] = value
        return result

    try:
        value = loads(text, object_pairs_hook=unique_object)
    except DuplicateKey:
        return None, "duplicate_json_key"
    except (JSONDecodeError, ValueError):
        return None, "answer_not_unambiguous_json"
    if not isinstance(value, dict) or set(value) != {key} or not isinstance(value[key], list):
        return None, "wrong_json_payload_schema"
    return value[key], None


def _string_items(values: list[Any]) -> tuple[list[str] | None, str | None]:
    if any(not isinstance(value, str) or not normalize_scientific_text(value).strip() for value in values):
        return None, "items_must_be_nonempty_strings"
    return [value.strip() for value in values], None


def _unique_identities(values: Iterable[str]) -> tuple[list[str], int]:
    identities: list[str] = []
    seen: set[str] = set()
    duplicates = 0
    for value in values:
        # Exact item identity after case/whitespace normalization. Preserve formula
        # punctuation and stoichiometry; free-text substring matching remains legacy-only.
        identity = re.sub(r"\s+", "", normalize_scientific_text(value).casefold())
        if identity in seen:
            duplicates += 1
        elif identity:
            identities.append(identity)
            seen.add(identity)
    return identities, duplicates


def _set_scores(expected_values: Iterable[str], predicted_values: Iterable[str]) -> dict[str, Any]:
    expected, expected_duplicates = _unique_identities(expected_values)
    predicted, predicted_duplicates = _unique_identities(predicted_values)
    hits = len(set(expected) & set(predicted))
    precision = hits / len(predicted) if predicted else 1.0
    recall = hits / len(expected) if expected else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "set_scored": True, "set_precision": precision, "set_recall": recall, "set_f1": f1,
        "set_expected_items": len(expected), "set_predicted_items": len(predicted), "set_hits": hits,
        "set_expected_duplicates": expected_duplicates, "set_predicted_duplicates": predicted_duplicates,
    }


def _rank_tau_b(expected: list[list[str]], predicted: list[list[str]]) -> float | None:
    expected_rank = {item: level for level, tied in enumerate(expected) for item in tied}
    predicted_rank = {item: level for level, tied in enumerate(predicted) for item in tied}
    concordant = discordant = tied_expected = tied_predicted = 0
    members = list(expected_rank)
    for index, left in enumerate(members):
        for right in members[index + 1 :]:
            expected_delta = expected_rank[left] - expected_rank[right]
            predicted_delta = predicted_rank[left] - predicted_rank[right]
            if expected_delta == 0 and predicted_delta == 0:
                continue
            if expected_delta == 0:
                tied_expected += 1
            elif predicted_delta == 0:
                tied_predicted += 1
            elif expected_delta * predicted_delta > 0:
                concordant += 1
            else:
                discordant += 1
    comparable = concordant + discordant + tied_expected + tied_predicted
    if not comparable:
        return None
    denominator = ((concordant + discordant + tied_expected) * (concordant + discordant + tied_predicted)) ** 0.5
    return (concordant - discordant) / denominator if denominator else None


def _rank_items(values: list[Any]) -> tuple[list[list[str]] | None, str | None]:
    if any(not isinstance(level, list) or not level for level in values):
        return None, "rank_levels_must_be_nonempty_lists"
    result: list[list[str]] = []
    seen: set[str] = set()
    for level in values:
        strings, error = _string_items(level)
        if error:
            return None, error
        identities, duplicates = _unique_identities(strings or [])
        if duplicates or not identities or seen.intersection(identities):
            return None, "duplicate_rank_member"
        seen.update(identities)
        result.append(identities)
    return result, None


def _explicit_collection_scores(item: BenchmarkItem, answer: str) -> dict[str, Any]:
    key = "items" if item.answer_format == "set" else "ranking"
    values, error = _json_answer(answer, key)
    if error:
        return {"scored": False, "correct": False, "unscored_reason": error,
                "set_scored": False, "rank_scored": False}
    if item.answer_format == "set":
        actual, error = _string_items(values or [])
        expected = item.expected_items
        if error:
            return {"scored": False, "correct": False, "unscored_reason": error,
                    "set_scored": False, "rank_scored": False}
        if any(not value.strip() for value in expected):
            return {"scored": False, "correct": False, "unscored_reason": "reference_contains_empty_item",
                    "set_scored": False, "rank_scored": False}
        metrics = _set_scores(expected, actual or [])
        return {"scored": True, "correct": metrics["set_f1"] >= 1.0, **metrics,
                "rank_scored": False, "collection_unscored_reason": "rank_not_requested"}

    expected, error = _rank_items(item.expected_ranking or []) if item.expected_ranking is not None else (
        None, "ranking_missing",
    )
    actual, actual_error = _rank_items(values or [])
    if error:
        return {"scored": False, "correct": False, "unscored_reason": f"reference_{error}",
                "set_scored": False, "rank_scored": False}
    if actual_error:
        return {"scored": False, "correct": False, "unscored_reason": actual_error,
                "set_scored": False, "rank_scored": False}
    expected_members = [item for level in expected or [] for item in level]
    actual_members = [item for level in actual or [] for item in level]
    metrics = _set_scores(expected_members, actual_members)
    exact = len(expected or []) == len(actual or []) and all(
        set(left) == set(right) for left, right in zip(expected or [], actual or [], strict=True)
    )
    if set(expected_members) != set(actual_members):
        return {"scored": True, "correct": False, **metrics, "rank_exact_match": False,
                "rank_scored": False, "kendall_tau_b": None, "rank_unscored_reason": "membership_mismatch"}
    tau = _rank_tau_b(expected or [], actual or [])
    return {"scored": True, "correct": exact, **metrics, "rank_exact_match": exact,
            "rank_scored": tau is not None, "kendall_tau_b": tau,
            "rank_unscored_reason": None if tau is not None else "no_comparable_pairs"}


def item_recall(answer: str, expected: Iterable[str]) -> float:
    """Share of expected items (materials, papers, dopants) named in the answer.

    Precision cannot be measured on free text; extra items are not penalized here."""
    expected_norm = {_norm(item) for item in expected if item}
    if not expected_norm:
        return 0.0
    text = _norm(answer)
    found = {item for item in expected_norm if item in text}
    return len(found) / len(expected_norm)


def rubric_coverage(answer: str, points: Sequence[str]) -> float:
    """Deterministic keyword coverage; each rubric point is 'a|b|c' alternatives."""
    if not points:
        return 0.0
    text = _norm(answer)
    hit = sum(any(_norm(option) in text for option in point.split("|") if option) for point in points)
    return hit / len(points)


def citation_scores(cited: Iterable[str], expected: Iterable[str]) -> dict[str, float]:
    cited_set, expected_set = set(cited), set(expected)
    if not expected_set:
        return {"citation_precision": 1.0 if not cited_set else 0.0, "citation_recall": 1.0}
    hit = len(cited_set & expected_set)
    return {
        "citation_precision": hit / len(cited_set) if cited_set else 0.0,
        "citation_recall": hit / len(expected_set),
    }


def score_item(item: BenchmarkItem, answer: str, cited_papers: Iterable[str] = ()) -> dict[str, Any]:
    refused = is_refusal(answer)
    scores: dict[str, Any] = {"refused": refused, "scored": True, "scorer_version": SCORER_VERSION,
                              "conditions_checked": False, "condition_semantic_scoring": "not_implemented"}
    if item.answer_format == "numeric_record":
        record_scores = numeric_record_scores(item, answer, refused=refused)
        if record_scores["reference_valid"] and not record_scores["refused"]:
            scores.update(citation_scores(cited_papers, item.expected_papers))
        scores.update(record_scores)
        return scores
    if not item.answerable:
        scores["correct"] = refused  # refusing an unanswerable question is the right answer
        if item.answer_format in {"set", "rank"}:
            scores.update({"set_scored": False, "rank_scored": False,
                           "collection_unscored_reason": "unanswerable_refusal"})
        return scores
    if refused:
        scores["correct"] = False
        if item.answer_format in {"set", "rank"}:
            scores.update({"set_scored": False, "rank_scored": False,
                           "collection_unscored_reason": "refusal"})
        return scores
    scores.update(citation_scores(cited_papers, item.expected_papers))
    if item.answer_format in {"set", "rank"}:
        collection = _explicit_collection_scores(item, answer)
        scores.update(collection)
        scores["collection_answer_format"] = item.answer_format
        return scores
    if item.category == "multihop":
        # These questions ask for a publication. Existing candidate CSVs may still name
        # the material in expected_items; that is not the answer to the question.
        scores["correct"] = (
            bool(item.expected_papers)
            and scores["citation_precision"] == 1.0
            and scores["citation_recall"] == 1.0
        )
    elif item.category in {"numeric", "aggregate"} and item.expected_value is not None:
        scores["correct"] = numeric_correct(
            answer, item.expected_value, tolerance=item.tolerance, unit=item.expected_unit,
        )
        scores["unit_checked"] = bool((item.expected_unit or "").strip())
        scores["conditions_checked"] = False
    elif item.expected_items:
        scores["item_recall"] = item_recall(answer, item.expected_items)
        scores["correct"] = scores["item_recall"] >= 0.999
        scores.update({"set_scored": False, "rank_scored": False,
                       "collection_unscored_reason": "legacy_free_text_recall_only"})
    elif item.rubric:
        scores["rubric"] = rubric_coverage(answer, item.rubric)
        scores["correct"] = scores["rubric"] >= 0.6
    else:
        scores["correct"] = False
    return scores


def refusal_metrics(items: Sequence[BenchmarkItem], refused: Sequence[bool]) -> dict[str, float]:
    """Precision / recall of refusing, with 'unanswerable' as the positive class."""
    tp = sum(1 for i, r in zip(items, refused, strict=True) if not i.answerable and r)
    fp = sum(1 for i, r in zip(items, refused, strict=True) if i.answerable and r)
    fn = sum(1 for i, r in zip(items, refused, strict=True) if not i.answerable and not r)
    return {
        "refusal_precision": tp / (tp + fp) if tp + fp else 0.0,
        "refusal_recall": tp / (tp + fn) if tp + fn else 0.0,
    }


def cohens_kappa(labels_a: Sequence[bool], labels_b: Sequence[bool]) -> float:
    """Agreement between the LLM judge and a human (judge calibration)."""
    n = len(labels_a)
    if n == 0 or n != len(labels_b):
        raise ValueError("label lists must be the same non-zero length")
    observed = sum(a == b for a, b in zip(labels_a, labels_b, strict=True)) / n
    pa, pb = sum(labels_a) / n, sum(labels_b) / n
    expected = pa * pb + (1 - pa) * (1 - pb)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)
