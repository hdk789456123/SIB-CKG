"""Offline runner fixtures for the opt-in numeric-record contract and prompt boundary."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy

import pytest

from backend.infrastructure.eval.numeric_contract import (
    CONDITION_SCORING_VERSION,
    validate_numeric_reference,
)
from backend.infrastructure.eval.qa_eval import SCORER_VERSION, BenchmarkItem
from backend.infrastructure.eval.qa_runner import (
    SystemAnswer,
    _question_for_system,
    load_benchmark,
    run_benchmark,
    save_results,
    summarize,
)


def _record():
    return {
        "material": "REF_SECRET_MATERIAL_85271", "property": "specific_capacity", "value": 137.59173,
        "unit": "mAh/g", "conditions": {"c_rate": 2.7182818, "cycle_number": 8642},
    }


def _item(item_id="record", **changes):
    data = {
        "id": item_id, "category": "numeric", "question": "Report the requested record.",
        "answer_format": "numeric_record", "expected_record": _record(),
        "expected_papers": ["P_SECRET_REFERENCE_471"], "rubric": ["RUBRIC_SECRET_618"],
    }
    data.update(changes)
    return BenchmarkItem.model_validate(data)


def _answer(record=None):
    return json.dumps({"record": _record() if record is None else record})


class FixtureSystem:
    name = "offline_numeric_record_fixture"

    def __init__(self, replies):
        self.replies = replies
        self.questions = []

    def answer(self, question):
        self.questions.append(question)
        reply = self.replies[len(self.questions) - 1]
        if isinstance(reply, Exception):
            raise reply
        return SystemAnswer(reply)


def test_numeric_prompt_is_generic_and_never_contains_reference_values_or_metadata():
    item = _item()
    question = _question_for_system(item)
    assert question.startswith(item.question + "\n")
    for required in (
        '"record"', '"material"', '"property"', '"value"', '"unit"', '"conditions"',
        "specific_capacity: mAh/g", "capacity_retention: %", "diffusion_coefficient: cm2/s",
        "current_density_mA_g (mA/g)", "c_rate (C)", "voltage_low_V (V)", "voltage_high_V (V)",
        "cycle_number (nonnegative integer cycles)", "temperature_C (degrees Celsius)",
    ):
        assert required in question
    for secret in (
        "REF_SECRET_MATERIAL_85271", "137.59173", "2.7182818", "8642",
        "P_SECRET_REFERENCE_471", "RUBRIC_SECRET_618", "expected_record", "expected_papers",
    ):
        assert secret not in question
    changed = _item(
        expected_record={"completely": "different and invalid"}, expected_value=999111,
        expected_unit="wrong", expected_papers=["DIFFERENT_PAPER"], rubric=["OTHER_RUBRIC"],
        tolerance=0.873621, answerable=False,
    )
    assert _question_for_system(changed) == question


def test_offline_jsonl_roundtrip_scores_each_field_and_reports_conservative_coverage(tmp_path):
    ids = ["good", "wrong_value", "wrong_condition", "unparsed", "refusal", "error", "bad_reference"]
    items = [_item(item_id) for item_id in ids]
    invalid_reference = _record()
    invalid_reference["conditions"] = {}
    items[-1] = _item(ids[-1], expected_record=invalid_reference)
    items.append(BenchmarkItem(
        id="legacy", category="numeric", question="Legacy numeric question",
        expected_value=130, expected_unit="mAh/g",
    ))
    benchmark = tmp_path / "local_benchmark.jsonl"
    benchmark.write_text("".join(item.model_dump_json() + "\n" for item in items))
    items = load_benchmark(benchmark)
    wrong_value, wrong_condition = _record(), _record()
    wrong_value["value"] = 1.0
    wrong_condition["conditions"]["cycle_number"] = 8643
    system = FixtureSystem([
        _answer(), _answer(wrong_value), _answer(wrong_condition), "137.59173 mAh/g",
        "No sufficient evidence.", TimeoutError("offline fixture error"), _answer(), "130 mAh/g at 5C",
    ])
    results = run_benchmark(items, system)
    summary = summarize(items, results)
    assert [row.correct for row in results] == [True, False, False, False, False, False, False, True]
    assert results[1].scores["value_correct"] is False
    assert results[1].scores["conditions_correct"] is True
    assert results[2].scores["value_correct"] is True
    assert results[2].scores["conditions_correct"] is False
    assert results[5].scores["unscored_reason"] == "system_error"
    assert results[6].scores["unscored_reason"].startswith("reference_")
    assert results[7].scores["conditions_checked"] is False
    for row in results[3:7]:
        assert row.correct is False and row.scores["numeric_record_scored"] is False
        assert not any(name.endswith("_correct") for name in row.scores)

    metrics = summary["numeric_record_metrics"]
    assert metrics["eligible_n"] == 7 and metrics["valid_reference_n"] == 6
    assert metrics["parsed_n"] == metrics["scored_n"] == metrics["conditions_checked_n"] == 3
    assert metrics["unscored_n"] == 4 and metrics["scoring_coverage"] == 0.4286
    assert metrics["accuracy"] == 0.1429 and metrics["scored_accuracy"] == 0.3333
    assert metrics["value_accuracy"] == metrics["conditions_accuracy"] == 0.6667
    assert metrics["material_accuracy"] == metrics["property_accuracy"] == metrics["unit_accuracy"] == 1.0
    assert metrics["field_accuracy_denominator"] == "scored_n"
    assert metrics["accuracy_denominator"] == "eligible_n"
    assert metrics["legacy_numeric_n"] == 1
    assert summary["accuracy"] == 0.25 and summary["errors"] == 1
    assert summary["condition_semantic_scoring"] == "partial_explicit_numeric_record_v1"
    assert summary["all_conditions_checked"] is False and summary["conditions_checked_n"] == 3
    assert summary["scorer_version"] == SCORER_VERSION

    output = tmp_path / "results.jsonl"
    save_results(results, output)
    saved = [json.loads(line) for line in output.read_text().splitlines()]
    assert saved[5]["scores"]["scorer_version"] == SCORER_VERSION
    assert saved[5]["scores"]["reference_valid"] is True
    assert saved[5]["scores"]["condition_semantic_scoring"] == CONDITION_SCORING_VERSION
    json.loads(json.dumps(summary, allow_nan=False))


@pytest.mark.parametrize("changes", [
    {"expected_record": None}, {"expected_record": {"bad": "schema"}}, {"answerable": False},
    {"category": "aggregate"}, {"expected_value": 999}, {"tolerance": -1},
])
def test_system_exception_preserves_reference_error_priority_and_never_scores_success(changes):
    item = _item(**changes)
    _, reference_error = validate_numeric_reference(item)
    assert reference_error is not None
    [result] = run_benchmark([item], FixtureSystem([TimeoutError("offline failure")]))
    assert result.error.startswith("TimeoutError") and result.correct is False
    assert result.scores["unscored_reason"] == f"reference_{reference_error}"
    assert result.scores["reference_valid"] is False
    assert result.scores["record_parsed"] is result.scores["numeric_record_scored"] is False
    metrics = summarize([item], [result])["numeric_record_metrics"]
    assert metrics["accuracy"] == 0.0 and metrics["valid_reference_n"] == metrics["scored_n"] == 0
    assert metrics["scored_accuracy"] is metrics["conditions_accuracy"] is None


def test_valid_reference_system_error_has_zero_coverage_and_null_field_accuracies():
    item = _item()
    results = run_benchmark([item], FixtureSystem([RuntimeError("offline failure")]))
    metrics = summarize([item], results)["numeric_record_metrics"]
    assert metrics["valid_reference_n"] == metrics["eligible_n"] == metrics["unscored_n"] == 1
    assert metrics["scored_n"] == metrics["parsed_n"] == metrics["scoring_coverage"] == 0
    assert metrics["accuracy"] == 0.0 and metrics["scored_accuracy"] is None
    assert metrics["unscored_reasons"] == {"system_error": 1}
    for field in ("value", "unit", "property", "material", "conditions"):
        assert metrics[f"{field}_accuracy"] is None


def test_all_valid_structured_records_report_scope_without_upgrading_legacy_items():
    item = _item()
    results = run_benchmark([item], FixtureSystem([_answer()]))
    summary = summarize([item], results)
    assert summary["all_conditions_checked"] is True
    assert summary["condition_semantic_scoring"] == CONDITION_SCORING_VERSION
    assert summary["numeric_record_metrics"]["accuracy"] == 1.0
    legacy = BenchmarkItem(id="old", category="numeric", question="Old question", expected_value=130)
    legacy_results = run_benchmark([legacy], FixtureSystem(["130 at an incorrect condition"]))
    legacy_summary = summarize([legacy], legacy_results)
    assert legacy_summary["condition_semantic_scoring"] == "not_implemented"
    assert legacy_summary["all_conditions_checked"] is False
    assert legacy_summary["numeric_record_metrics"]["eligible_n"] == 0
    assert legacy_summary["numeric_record_metrics"]["accuracy"] is None


def test_summary_hashes_bind_content_contract_and_scorer_with_stable_canonical_json():
    item = _item()

    def hashes(benchmark_item):
        return summarize([benchmark_item], run_benchmark([benchmark_item], FixtureSystem([_answer()])))

    summary = hashes(item)
    canonical = json.dumps([item.model_dump(mode="json")], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    assert summary["benchmark_content_sha256"] == hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    reordered_record = dict(reversed(list(_record().items())))
    reordered_record["conditions"] = dict(reversed(list(reordered_record["conditions"].items())))
    reordered = hashes(_item(expected_record=reordered_record))
    assert reordered["benchmark_content_sha256"] == summary["benchmark_content_sha256"]
    assert reordered["benchmark_contract_sha256"] == summary["benchmark_contract_sha256"]
    reworded = hashes(_item(question="A reworded question with the same scoring contract."))
    assert reworded["benchmark_content_sha256"] != summary["benchmark_content_sha256"]
    assert reworded["benchmark_contract_sha256"] == summary["benchmark_contract_sha256"]
    changed_record = deepcopy(_record())
    changed_record["conditions"]["cycle_number"] += 1
    changed = hashes(_item(expected_record=changed_record))
    assert changed["benchmark_content_sha256"] != summary["benchmark_content_sha256"]
    assert changed["benchmark_contract_sha256"] != summary["benchmark_contract_sha256"]
    assert summary["scorer_version"] == SCORER_VERSION and summary["benchmark_items_n"] == 1


def test_invalid_nonfinite_reference_still_has_json_safe_audit_hashes():
    record = _record()
    record["value"] = float("nan")
    item = _item(expected_record=record)
    summary = summarize([item], run_benchmark([item], FixtureSystem([TimeoutError("offline")])))
    assert summary["numeric_record_metrics"]["valid_reference_n"] == 0
    assert summary["benchmark_invalid_nonfinite_values_tagged"] is True
    assert len(summary["benchmark_content_sha256"]) == len(summary["benchmark_contract_sha256"]) == 64
    json.dumps(summary, allow_nan=False)


@pytest.mark.parametrize("duplicate", ["expected_record", "conditions", "c_rate", "answer_format"])
def test_real_jsonl_rejects_duplicate_contract_keys_at_every_depth(tmp_path, duplicate):
    row = _item().model_dump(mode="json")
    if duplicate in {"expected_record", "answer_format"}:
        value = json.dumps(row[duplicate], separators=(",", ":"))
        text = json.dumps(row, separators=(",", ":"))[:-1] + f',"{duplicate}":{value}' + "}"
    else:
        record = json.dumps(row.pop("expected_record"), separators=(",", ":"))
        if duplicate == "conditions":
            record = record[:-1] + ',"conditions":{"c_rate":9.0}}'
        else:
            record = record.replace('"c_rate":2.7182818', '"c_rate":2.7182818,"c_rate":9.0')
        text = json.dumps(row, separators=(",", ":"))[:-1] + ',"expected_record":' + record + "}"
    path = tmp_path / "ambiguous_benchmark.jsonl"
    path.write_text("\n" + text + "\n")
    with pytest.raises(ValueError, match="duplicate_json_key") as error:
        load_benchmark(path)
    assert f"{path}:2:" in str(error.value)


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_real_jsonl_rejects_nonstandard_or_overflowing_json_numbers(tmp_path, token):
    text = _item().model_dump_json().replace('"value":137.59173', f'"value":{token}')
    assert token in text
    path = tmp_path / "nonfinite_benchmark.jsonl"
    path.write_text(text + "\n")
    with pytest.raises(ValueError, match="non_finite_json_number"):
        load_benchmark(path)


@pytest.mark.parametrize("text", [
    '```json {"id":"x","category":"numeric","question":"q"}```',
    '[{"id":"x","category":"numeric","question":"q"}]',
    '{"id":"x","category":"numeric","question":"q"} // comment',
])
def test_real_jsonl_rejects_non_jsonl_wrappers_and_comments(tmp_path, text):
    path = tmp_path / "invalid_syntax.jsonl"
    path.write_text(text + "\n")
    with pytest.raises(ValueError, match="invalid benchmark JSON"):
        load_benchmark(path)


def test_real_jsonl_preserves_normal_legacy_scoring_and_defers_scientific_reference_errors(tmp_path):
    legacy = {"id": "old", "category": "numeric", "question": "Old numeric question", "expected_value": 130}
    invalid_reference = _item("invalid_scientific_reference").model_dump(mode="json")
    invalid_reference["expected_record"]["conditions"] = {}
    path = tmp_path / "normal_legacy_and_invalid_reference.jsonl"
    path.write_text(json.dumps(legacy) + "\n" + json.dumps(invalid_reference) + "\n")
    loaded = load_benchmark(path)
    assert loaded[0].answer_format is None and loaded[0].expected_value == 130
    assert loaded[1].expected_record["conditions"] == {}
    results = run_benchmark(loaded, FixtureSystem(["130 at an incorrect condition", _answer()]))
    assert results[0].correct is True and results[0].scores["conditions_checked"] is False
    assert results[1].correct is False and results[1].scores["reference_valid"] is False
    assert results[1].scores["unscored_reason"].startswith("reference_")


def test_contract_hash_includes_the_actual_generic_format_guidance(monkeypatch):
    from backend.infrastructure.eval import qa_runner

    item = _item()
    results = run_benchmark([item], FixtureSystem([_answer()]))
    before = summarize([item], results)
    original = qa_runner._question_for_system
    monkeypatch.setattr(qa_runner, "_question_for_system", lambda row: original(row) + "\nGeneric format addition.")
    with pytest.raises(ValueError, match="contract|prompt"):
        summarize([item], results)
    after = summarize([item], run_benchmark([item], FixtureSystem([_answer()])))
    assert after["benchmark_content_sha256"] == before["benchmark_content_sha256"]
    assert after["benchmark_contract_sha256"] != before["benchmark_contract_sha256"]
