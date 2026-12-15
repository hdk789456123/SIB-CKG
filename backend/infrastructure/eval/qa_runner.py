"""Run benchmark-v2 questions through interchangeable systems and summarize (plan v2, R5).

A *system* is anything with ``answer(question) -> SystemAnswer``; the production workflow, a
no-retrieval LLM baseline and ablated workflows all plug in the same way, so every number in
the thesis comes from one loop and one scorer. Per-question latency and the full answer text
are stored so failures can be inspected and any score recomputed offline.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Protocol

from backend.infrastructure.eval.numeric_contract import (
    CONDITION_SCORING_VERSION,
    strict_json_object,
    validate_numeric_reference,
)
from backend.infrastructure.eval.qa_eval import (
    SCORER_VERSION,
    BenchmarkItem,
    refusal_metrics,
    score_item,
)
from backend.infrastructure.eval.stats import (
    bootstrap_mean_ci,
    mcnemar_exact,
    paired_bootstrap_diff,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import CANONICAL_UNITS


@dataclass
class SystemAnswer:
    text: str
    cited_papers: list[str] = field(default_factory=list)
    cost_tokens: int | None = None


class QASystem(Protocol):
    name: str

    def answer(self, question: str) -> SystemAnswer: ...


@dataclass
class ItemResult:
    item_id: str
    category: str
    correct: bool
    refused: bool
    answerable: bool
    latency_s: float
    answer: str
    error: str = ""
    scores: dict[str, Any] = field(default_factory=dict)
    cited_papers: list[str] = field(default_factory=list)
    cost_tokens: int | None = None
    system_name: str = ""
    benchmark_items_n: int = 0
    item_position: int = 0
    benchmark_content_sha256: str = ""
    benchmark_contract_sha256: str = ""
    item_content_sha256: str = ""
    system_prompt_sha256: str = ""
    result_sha256: str = ""


RESULT_SCHEMA_VERSION = "qa_bound_result_v1"


def _result_hash(result: ItemResult) -> str:
    payload = {key: value for key, value in asdict(result).items() if key != "result_sha256"}
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()


def _validate_result(result: ItemResult) -> None:
    if (type(result.correct) is not bool or type(result.refused) is not bool or type(result.answerable) is not bool
            or not isinstance(result.answer, str) or not isinstance(result.error, str)
            or not isinstance(result.item_id, str) or not result.item_id.strip()
            or not isinstance(result.category, str) or not result.category.strip()
            or type(result.latency_s) not in (int, float) or not math.isfinite(result.latency_s)
            or result.latency_s < 0):
        raise ValueError("invalid result fields")
    if (not isinstance(result.cited_papers, list)
            or any(not isinstance(p, str) or not p.strip() for p in result.cited_papers)):
        raise ValueError("invalid result citation list")
    if result.cost_tokens is not None and (type(result.cost_tokens) is not int or result.cost_tokens < 0):
        raise ValueError("invalid result token usage")
    if not isinstance(result.scores, dict) or result.scores.get("scorer_version") != SCORER_VERSION:
        raise ValueError("result scorer version differs from current scoring contract")
    hashes = (result.benchmark_content_sha256, result.benchmark_contract_sha256,
              result.item_content_sha256, result.system_prompt_sha256, result.result_sha256)
    if (not isinstance(result.system_name, str) or not result.system_name.strip()
            or any(not isinstance(h, str) or len(h) != 64
            or any(c not in "0123456789abcdef" for c in h) for h in hashes)):
        raise ValueError("result is missing complete benchmark and prompt bindings")
    if _result_hash(result) != result.result_sha256:
        raise ValueError("result content changed after binding")


def _validate_result_sequence(results: Sequence[ItemResult]) -> None:
    if not results:
        raise ValueError("empty result sequence cannot define an evaluation")
    identifiers = [row.item_id for row in results]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("duplicate result IDs")
    for row in results:
        _validate_result(row)
        if type(row.benchmark_items_n) is not int or row.benchmark_items_n != len(results):
            raise ValueError("result count does not cover the complete bound benchmark")
    if any(type(row.item_position) is not int or row.item_position != i
           for i, row in enumerate(results, 1)):
        raise ValueError("result order differs from its bound item positions")
    if len({(r.system_name, r.benchmark_content_sha256, r.benchmark_contract_sha256) for r in results}) != 1:
        raise ValueError("results mix systems or benchmark bindings")


def _benchmark_fingerprints(items: Sequence[BenchmarkItem]) -> dict[str, object]:
    """Bind saved scores to ordered benchmark content and its scoring contract.

    Invalid references can contain non-finite Python floats. Tag those invalid values
    explicitly so they remain auditable without emitting nonstandard JSON constants.
    Valid benchmark content uses ordinary sorted, compact UTF-8 canonical JSON.
    """
    nonfinite = False

    def json_value(value: Any) -> Any:
        nonlocal nonfinite
        if isinstance(value, float) and not math.isfinite(value):
            nonfinite = True
            return {"__invalid_nonfinite_float__": str(value)}
        if isinstance(value, dict):
            return {key: json_value(child) for key, child in value.items()}
        if isinstance(value, list):
            return [json_value(child) for child in value]
        return value

    def digest(payload: Any) -> str:
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    content = json_value([item.model_dump(mode="python") for item in items])
    contract = {
        "contract_version": "benchmark_v2_scoring_fields_v1", "scorer_version": SCORER_VERSION,
        "items": [{key: value for key, value in row.items() if key != "question"} for row in content],
        "system_format_contracts": [
            _question_for_system(item)[len(item.question):] for item in items
        ],
    }
    return {
        "benchmark_content_sha256": digest(content), "benchmark_contract_sha256": digest(contract),
        "benchmark_items_n": len(items),
        "benchmark_contract_version": "benchmark_v2_scoring_fields_v1",
        "benchmark_hash_canonicalization": "json_utf8_sorted_keys_compact_v1",
        "benchmark_invalid_nonfinite_values_tagged": nonfinite,
    }


def _numeric_record_metrics(
    by_id: dict[str, BenchmarkItem], results: Sequence[ItemResult],
) -> dict[str, object]:
    eligible = [row for row in results if by_id[row.item_id].answer_format == "numeric_record"]
    scored = [row for row in eligible if row.scores.get("numeric_record_scored") is True]
    unscored = [row for row in eligible if row.scores.get("numeric_record_scored") is not True]
    valid_references = sum(validate_numeric_reference(by_id[row.item_id])[1] is None for row in eligible)
    correct = sum(row.correct for row in scored)
    metrics: dict[str, object] = {
        "eligible_n": len(eligible), "valid_reference_n": valid_references,
        "parsed_n": sum(row.scores.get("record_parsed") is True for row in eligible),
        "scored_n": len(scored), "unscored_n": len(unscored),
        "scoring_coverage": round(len(scored) / len(eligible), 4) if eligible else 0.0,
        "reference_coverage": round(valid_references / len(eligible), 4) if eligible else 0.0,
        "parse_coverage": round(sum(row.scores.get("record_parsed") is True for row in eligible) / len(eligible), 4)
        if eligible else 0.0,
        "correct_n": correct, "accuracy": round(correct / len(eligible), 4) if eligible else None,
        "scored_accuracy": round(correct / len(scored), 4) if scored else None,
        "accuracy_denominator": "eligible_n", "field_accuracy_denominator": "scored_n",
        "accuracy_definition": "exact record success over all eligible records; unscored records are non-success",
        "conditions_checked_n": sum(row.scores.get("conditions_checked") is True for row in scored),
        "condition_semantic_scoring": CONDITION_SCORING_VERSION,
        "legacy_numeric_n": sum(
            by_id[row.item_id].category == "numeric" and by_id[row.item_id].answer_format != "numeric_record"
            for row in results
        ),
        "unscored_reasons": dict(Counter(str(row.scores.get("unscored_reason") or "unspecified") for row in unscored)),
    }
    for field_name in ("value", "unit", "property", "material", "conditions"):
        metrics[f"{field_name}_accuracy"] = round(
            sum(row.scores.get(f"{field_name}_correct") is True for row in scored) / len(scored), 4,
        ) if scored else None
    return metrics


def _question_for_system(item: BenchmarkItem) -> str:
    """Pass only the format contract to systems, never expected answers/ranks."""
    if item.answer_format == "numeric_record":
        properties = "; ".join(f"{name}: {unit}" for name, unit in CANONICAL_UNITS.items())
        return item.question + (
            '\nReturn only one JSON object with exactly the key "record". Its value must have exactly '
            'these keys: "material" (the exact reported sample label as a nonempty string), '
            '"property" (a canonical property name), "value" (a finite JSON number), '
            '"unit" (a unit string), and "conditions" (an object of finite JSON numbers). '
            'Use only conditions requested by the question and explicitly supported by the evidence; '
            'do not invent unknown conditions or use null. Canonical property units are: ' + properties + '. '
            'The only allowed condition keys and their fixed units are: current_density_mA_g (mA/g), '
            'c_rate (C), voltage_low_V (V), voltage_high_V (V), cycle_number (nonnegative integer cycles), '
            'temperature_C (degrees Celsius). Return at least one explicit condition. '
            'If the requested record cannot be established, respond with a plain refusal.'
        )
    if item.answer_format == "set":
        return item.question + (
            '\nReturn only a JSON object with key "items" and a list of complete item names. '
            'Include every item in your answer and use an empty list for an empty set. '
            'If the question cannot be answered, respond with a plain refusal.'
        )
    if item.answer_format == "rank":
        return item.question + (
            '\nReturn only a JSON object with key "ranking". Its value must be a list '
            'of nonempty lists from best to worst; names in the same inner list are tied. '
            'List each item once. Use an empty list for an empty ranking. '
            'If the question cannot be answered, respond with a plain refusal.'
        )
    return item.question


def _score_response(item: BenchmarkItem, answer: SystemAnswer, error: str) -> dict[str, Any]:
    scores = score_item(item, answer.text, answer.cited_papers) if not error else {
            "correct": False, "refused": False, "scored": True, "scorer_version": SCORER_VERSION,
            "conditions_checked": False, "condition_semantic_scoring": "not_implemented",
        }
    if error and item.answer_format in {"set", "rank"}:
        scores.update({"scored": False, "set_scored": False, "rank_scored": False,
                           "unscored_reason": "system_error", "collection_unscored_reason": "system_error"})
    if error and item.answer_format == "numeric_record":
        reference, reference_error = validate_numeric_reference(item)
        reference_valid = reference is not None and reference_error is None
        scores.update({
                "scored": False, "numeric_record_eligible": True, "numeric_record_scored": False,
                "record_parsed": False, "reference_valid": reference_valid, "conditions_checked": False,
                "condition_semantic_scoring": CONDITION_SCORING_VERSION,
                "unscored_reason": f"reference_{reference_error or 'invalid_record'}"
                if not reference_valid else "system_error",
            })
    return scores


def run_benchmark(items: Sequence[BenchmarkItem], system: QASystem) -> list[ItemResult]:
    """Keep every failed call and bind all outputs before exposing scores or comparisons."""
    items = list(items)
    identifiers = [item.id for item in items]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("duplicate benchmark IDs")
    if not items or not isinstance(system.name, str) or not system.name.strip():
        raise ValueError("nonempty benchmark and system name required")
    bindings = _benchmark_fingerprints(items)
    prompts = [_question_for_system(item) for item in items]
    item_hashes = [str(_benchmark_fingerprints([item])["benchmark_content_sha256"]) for item in items]
    results: list[ItemResult] = []
    for position, (item, prompt, item_hash) in enumerate(zip(items, prompts, item_hashes, strict=True), 1):
        started = time.perf_counter()
        error, answer = "", SystemAnswer("")
        try:
            response = system.answer(prompt)
            if (not isinstance(response, SystemAnswer) or not isinstance(response.text, str)
                    or not isinstance(response.cited_papers, list)
                    or any(not isinstance(p, str) or not p.strip() for p in response.cited_papers)
                    or response.cost_tokens is not None
                    and (type(response.cost_tokens) is not int or response.cost_tokens < 0)):
                raise ValueError("invalid system output or token usage")
            answer = response
        except Exception as exc:  # noqa: BLE001 - a crash remains a data point
            error = f"{type(exc).__name__}: {str(exc)[:200]}"
        elapsed = time.perf_counter() - started
        scores = _score_response(item, answer, error)
        result = ItemResult(
                item_id=item.id, category=item.category, correct=bool(scores.get("correct")),
                refused=bool(scores.get("refused")), answerable=item.answerable, latency_s=round(elapsed, 3),
                answer=answer.text, error=error, scores={k: v for k, v in scores.items() if k not in {"correct", "refused"}},
                cited_papers=list(answer.cited_papers), cost_tokens=answer.cost_tokens, system_name=system.name,
                benchmark_items_n=len(items), item_position=position,
                benchmark_content_sha256=str(bindings["benchmark_content_sha256"]),
                benchmark_contract_sha256=str(bindings["benchmark_contract_sha256"]), item_content_sha256=item_hash,
                system_prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
        )
        result.result_sha256 = _result_hash(result)
        results.append(result)
    if bindings != _benchmark_fingerprints(items):
        raise ValueError("benchmark changed while systems were running")
    return results


def summarize(
    items: Sequence[BenchmarkItem], results: Sequence[ItemResult], *,
    qualitative_categories: set[str] | frozenset[str] = frozenset(),
) -> dict[str, object]:
    _validate_result_sequence(results)
    ids = [item.id for item in items]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate benchmark IDs")
    if [row.item_id for row in results] != ids:
        raise ValueError("results must be complete and in benchmark order")
    bindings = _benchmark_fingerprints(items)
    for item, result in zip(items, results, strict=True):
        if (result.benchmark_content_sha256 != bindings["benchmark_content_sha256"]
                or result.benchmark_contract_sha256 != bindings["benchmark_contract_sha256"]
                or result.item_content_sha256 != _benchmark_fingerprints([item])["benchmark_content_sha256"]
                or result.system_prompt_sha256 != hashlib.sha256(_question_for_system(item).encode()).hexdigest()
                or result.category != item.category or result.answerable != item.answerable):
            raise ValueError("result benchmark, contract or prompt binding mismatch")
        expected = _score_response(item, SystemAnswer(result.answer, result.cited_papers, result.cost_tokens), result.error)
        if (result.correct != bool(expected.get("correct")) or result.refused != bool(expected.get("refused"))
                or result.scores != {k: v for k, v in expected.items() if k not in {"correct", "refused"}}):
            raise ValueError("result score differs from deterministic replay")
    if qualitative_categories:
        # Validate/replay the entire executed set above, then report quantitative
        # rates only over the declared eligible subset. Costs, errors and latency
        # retain all executed questions. No saved score or answer is changed.
        eligible = [i for i, r in enumerate(results) if r.category not in qualitative_categories]
        if not eligible:
            raise ValueError("qualitative-only sets have no quantitative denominator")
        from dataclasses import replace

        subset_items = [items[i] for i in eligible]
        bindings = _benchmark_fingerprints(subset_items)
        subset_results = []
        for position, i in enumerate(eligible, 1):
            result = replace(results[i], item_position=position, benchmark_items_n=len(eligible),
                benchmark_content_sha256=bindings["benchmark_content_sha256"],
                benchmark_contract_sha256=bindings["benchmark_contract_sha256"])
            result.result_sha256 = _result_hash(result)
            subset_results.append(result)
        report = summarize(subset_items, subset_results)
        latencies = sorted(r.latency_s for r in results)
        report.update(n=len(results), quantitative_n=len(eligible),
            qualitative_n=len(results) - len(eligible),
            errors=sum(bool(r.error) for r in results),
            latency_p50_s=latencies[len(latencies) // 2],
            latency_p95_s=latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))],
            token_usage={
                "known_n": sum(r.cost_tokens is not None for r in results),
                "unknown_n": sum(r.cost_tokens is None for r in results),
                "known_total_tokens": sum(r.cost_tokens or 0 for r in results),
                "total_tokens": sum(r.cost_tokens for r in results) if all(r.cost_tokens is not None for r in results) else None,
                "monetary_cost": None,
            }, **_benchmark_fingerprints(items))
        report["accuracy_definition"] = "declared quantitative categories only; qualitative cases excluded from every quality rate"
        for category in sorted(qualitative_categories):
            count = sum(r.category == category for r in results)
            if count:
                report["by_category"][category] = {"n": count, "reporting": "qualitative_only"}
        return report
    by_id = {item.id: item for item in items}
    ordered = [by_id[result.item_id] for result in results]
    by_category: dict[str, list[float]] = defaultdict(list)
    for result in results:
        by_category[result.category].append(float(result.correct))
    overall = [float(result.correct) for result in results]
    mean, low, high = bootstrap_mean_ci(overall)
    latencies = sorted(result.latency_s for result in results)
    citation = [r.scores for r in results if "citation_recall" in r.scores]
    summary: dict[str, object] = {
        "n": len(results),
        "accuracy": round(mean, 4),
        "accuracy_ci95": [round(low, 4), round(high, 4)],
        "by_category": {name: {"n": len(v), "accuracy": round(sum(v) / len(v), 4)} for name, v in sorted(by_category.items())},
        "errors": sum(1 for r in results if r.error),
        "latency_p50_s": latencies[len(latencies) // 2] if latencies else 0.0,
        "latency_p95_s": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else 0.0,
        "result_schema_version": RESULT_SCHEMA_VERSION,
        "system_name": results[0].system_name,
        "token_usage": {
            "known_n": sum(r.cost_tokens is not None for r in results),
            "unknown_n": sum(r.cost_tokens is None for r in results),
            "known_total_tokens": sum(r.cost_tokens for r in results if r.cost_tokens is not None),
            "total_tokens": sum(r.cost_tokens for r in results if r.cost_tokens is not None)
            if all(r.cost_tokens is not None for r in results) else None,
            "monetary_cost": None,
        },
        **refusal_metrics(ordered, [r.refused for r in results]),
    }
    if citation:
        summary["citation_precision"] = round(sum(float(c["citation_precision"]) for c in citation) / len(citation), 4)
        summary["citation_recall"] = round(sum(float(c["citation_recall"]) for c in citation) / len(citation), 4)
    scored = [result for result in results if result.scores.get("scored", True)]
    summary.update({
        "accuracy_definition": "conservative all-question accuracy; unparsed explicit answers count as non-success",
        "scorer_version": SCORER_VERSION,
        "condition_semantic_scoring": "not_implemented",
        "scored_n": len(scored), "unscored_n": len(results) - len(scored),
        "scoring_coverage": round(len(scored) / len(results), 4) if results else 0.0,
        "scored_accuracy": round(sum(result.correct for result in scored) / len(scored), 4) if scored else None,
        "unscored_reasons": dict(Counter(str(result.scores.get("unscored_reason", "unspecified"))
                                         for result in results if not result.scores.get("scored", True))),
    })
    numeric_metrics = _numeric_record_metrics(by_id, results)
    conditions_checked = sum(result.scores.get("conditions_checked") is True for result in results)
    summary.update({
        **_benchmark_fingerprints(items), "numeric_record_metrics": numeric_metrics,
        "conditions_checked_n": conditions_checked,
        "condition_scoring_coverage": round(conditions_checked / len(results), 4) if results else 0.0,
        "all_conditions_checked": bool(results) and conditions_checked == len(results),
    })
    if numeric_metrics["eligible_n"]:
        summary["condition_semantic_scoring"] = CONDITION_SCORING_VERSION if (
            conditions_checked == len(results)
        ) else "partial_explicit_numeric_record_v1"
    explicit = [result for result in results if by_id[result.item_id].answer_format in {"set", "rank"}]
    if explicit:
        set_results = [result for result in explicit if result.scores.get("set_scored")]
        rank_eligible = [result for result in explicit if by_id[result.item_id].answer_format == "rank"]
        rank_results = [result for result in rank_eligible if result.scores.get("rank_scored")]

        def metric_mean(rows: list[ItemResult], key: str) -> float | None:
            return round(sum(float(result.scores[key]) for result in rows) / len(rows), 4) if rows else None

        summary["collection_metrics"] = {
            "set": {"eligible_n": len(explicit), "scored_n": len(set_results),
                    "unscored_n": len(explicit) - len(set_results),
                    "precision": metric_mean(set_results, "set_precision"),
                    "recall": metric_mean(set_results, "set_recall"), "f1": metric_mean(set_results, "set_f1")},
            "rank": {"eligible_n": len(rank_eligible), "scored_n": len(rank_results),
                     "unscored_n": len(rank_eligible) - len(rank_results),
                     "kendall_tau_b": metric_mean(rank_results, "kendall_tau_b")},
        }
    return summary


def compare(
    results_a: Sequence[ItemResult], results_b: Sequence[ItemResult], *,
    qualitative_categories: set[str] | frozenset[str] = frozenset(),
) -> dict[str, object]:
    """Paired comparison on identical questions: McNemar exact test and paired bootstrap."""
    _validate_result_sequence(results_a)
    _validate_result_sequence(results_b)
    if [r.item_id for r in results_a] != [r.item_id for r in results_b]:
        raise ValueError("systems were not evaluated on the same questions in the same order")
    for left, right in zip(results_a, results_b, strict=True):
        if ((left.benchmark_content_sha256, left.benchmark_contract_sha256, left.item_content_sha256,
                left.system_prompt_sha256, left.category, left.answerable)
                != (right.benchmark_content_sha256, right.benchmark_contract_sha256, right.item_content_sha256,
                    right.system_prompt_sha256, right.category, right.answerable)):
            raise ValueError("systems have incompatible benchmark or scoring contract bindings")
    eligible = [i for i, r in enumerate(results_a) if r.category not in qualitative_categories]
    if not eligible:
        raise ValueError("no quantitative pairs")
    a = [results_a[i].correct for i in eligible]
    b = [results_b[i].correct for i in eligible]
    diff, low, high = paired_bootstrap_diff([float(x) for x in a], [float(x) for x in b])
    return {"accuracy_diff_a_minus_b": round(diff, 4), "diff_ci95": [round(low, 4), round(high, 4)],
            "paired_n": len(a), "executed_paired_n": len(results_a),
            "qualitative_excluded_n": len(results_a) - len(a),
            "benchmark_content_sha256": results_a[0].benchmark_content_sha256,
            "benchmark_contract_sha256": results_a[0].benchmark_contract_sha256,
            "system_a": results_a[0].system_name, "system_b": results_b[0].system_name, **mcnemar_exact(a, b)}


def load_benchmark(path: Path, split: str | None = None) -> list[BenchmarkItem]:
    items = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        # Benchmark files are JSONL objects, not the optionally fenced answer format.
        # Check syntax without applying the scientific reference contract at load time.
        payload, error = strict_json_object(line) if line.lstrip().startswith("{") else (
            None, "benchmark_line_must_be_json_object",
        )
        if error or payload is None:
            raise ValueError(f"invalid benchmark JSON at {path}:{line_number}: {error or 'invalid_object'}")
        items.append(BenchmarkItem.model_validate(payload))
    ids = [item.id for item in items]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate benchmark ids in {path}")
    return [item for item in items if split in (None, "all", item.split)]


def save_results(results: Sequence[ItemResult], path: Path) -> None:
    _validate_result_sequence(results)
    payload = "".join(json.dumps(asdict(r), ensure_ascii=False, allow_nan=False) + "\n" for r in results)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(payload)


def load_results(path: Path) -> list[ItemResult]:
    """Read bound results strictly; historical unbound files remain ineligible for comparison."""
    result = []
    allowed = {f.name for f in fields(ItemResult)}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        value, error = strict_json_object(line)
        if error or value is None or set(value) != allowed:
            raise ValueError(f"invalid or legacy result schema at {path}:{line_number}")
        result.append(ItemResult(**value))
    _validate_result_sequence(result)
    return result
