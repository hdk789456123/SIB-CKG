from __future__ import annotations

from copy import deepcopy

import pytest

from backend.infrastructure.eval.qa_eval import BenchmarkItem
from backend.infrastructure.eval.qa_runner import SystemAnswer, compare, run_benchmark, summarize


def items():
    return [BenchmarkItem(id="n1", category="numeric", question="Capacity of A?",
                          expected_value=130, expected_unit="mAh/g", expected_papers=["P1"]),
            BenchmarkItem(id="u1", category="unanswerable", question="Unsupported X?", answerable=False)]


class Fixture:
    name = "fixture"

    def answer(self, question):
        return SystemAnswer("130 mAh/g", ["P1"], 17) if "Capacity" in question else SystemAnswer("No sufficient evidence.")


@pytest.mark.parametrize("change", [dict(question="Different question?"), dict(expected_value=120),
    dict(expected_papers=["P2"]), dict(tolerance=0.1), dict(split="dev")])
def test_same_ids_with_different_content_never_compare(change):
    original = items()
    changed = [BenchmarkItem.model_validate({**original[0].model_dump(), **change}), original[1]]
    with pytest.raises(ValueError, match="benchmark|binding|contract"):
        compare(run_benchmark(original, Fixture()), run_benchmark(changed, Fixture()))


@pytest.mark.parametrize("which", ["missing", "duplicate", "reordered"])
def test_summary_requires_complete_unique_ordered_results(which):
    questions = items()
    results = run_benchmark(questions, Fixture())
    malformed = {"missing": results[:1], "duplicate": [results[0], results[0]],
                 "reordered": list(reversed(results))}[which]
    with pytest.raises(ValueError, match="complete|order|duplicate"):
        summarize(questions, malformed)


def test_duplicate_questions_fail_before_system_call():
    class MustNotCall(Fixture):
        def answer(self, question):
            pytest.fail("invalid benchmark should fail before spending model tokens")
    with pytest.raises(ValueError, match="duplicate"):
        run_benchmark([items()[0], items()[0]], MustNotCall())


def test_per_question_bindings_citations_and_known_usage_are_preserved():
    questions = items()
    result = run_benchmark(questions, Fixture())[0]
    assert len(result.benchmark_content_sha256) == len(result.benchmark_contract_sha256) == 64
    assert len(result.item_content_sha256) == len(result.system_prompt_sha256) == 64
    assert result.cited_papers == ["P1"]
    assert result.cost_tokens == 17 and result.system_name == "fixture"
    summary = summarize(questions, run_benchmark(questions, Fixture()))
    assert summary["token_usage"]["known_n"] == 1 and summary["token_usage"]["unknown_n"] == 1
    assert summary["token_usage"]["known_total_tokens"] == 17
    assert summary["token_usage"]["total_tokens"] is None


def test_changed_format_instruction_cannot_relabel_old_results(monkeypatch):
    from backend.infrastructure.eval import qa_runner
    questions = items()
    results = run_benchmark(questions, Fixture())
    original = qa_runner._question_for_system
    monkeypatch.setattr(qa_runner, "_question_for_system", lambda item: original(item) + "\nChanged format")
    with pytest.raises(ValueError, match="contract|prompt|binding"):
        summarize(questions, results)


@pytest.mark.parametrize("key,value", [("answer", "wrong"), ("cited_papers", ["WRONG"]),
    ("correct", False), ("refused", True), ("category", "mechanism"), ("answerable", False),
    ("scores", {"scorer_version": "different"})])
def test_saved_result_tampering_is_not_silently_summarized(key, value):
    questions = items()
    results = run_benchmark(questions, Fixture())
    setattr(results[0], key, value)
    with pytest.raises(ValueError, match="result|score|binding"):
        summarize(questions, results)


def test_pairing_requires_per_item_content_and_scorer_version():
    a = run_benchmark(items(), Fixture())
    b = deepcopy(a)
    b[0].scores["scorer_version"] = "different"
    with pytest.raises(ValueError, match="score|binding"):
        compare(a, b)


def test_unknown_usage_is_null_and_explicit_zero_remains_known():
    class Zero(Fixture):
        def answer(self, question):
            return SystemAnswer("No sufficient evidence.", cost_tokens=0)
    default = SystemAnswer("answer")
    assert default.cost_tokens is None
    summary = summarize(items(), run_benchmark(items(), Zero()))
    assert summary["token_usage"]["known_n"] == 2
    assert summary["token_usage"]["total_tokens"] == 0


@pytest.mark.parametrize("value", [-1, True, 2.5, float("nan"), "3"])
def test_invalid_token_usage_is_recorded_as_failed_system_output(value):
    class Bad(Fixture):
        def answer(self, question):
            return SystemAnswer("130 mAh/g", cost_tokens=value)
    result = run_benchmark(items()[:1], Bad())[0]
    assert not result.correct and result.error
    assert result.cost_tokens is None


def test_result_with_missing_bindings_cannot_enter_new_comparison():
    results = run_benchmark(items(), Fixture())
    results[0].benchmark_content_sha256 = ""
    with pytest.raises(ValueError, match="binding"):
        compare(results, results)


def test_two_identical_truncated_result_sets_are_not_a_complete_comparison():
    results = run_benchmark(items(), Fixture())
    with pytest.raises(ValueError, match="complete|count"):
        compare(results[:1], results[:1])


def test_bound_item_position_prevents_saving_or_comparing_reordered_runs(tmp_path):
    from backend.infrastructure.eval.qa_runner import save_results
    results = list(reversed(run_benchmark(items(), Fixture())))
    with pytest.raises(ValueError, match="order|position"):
        save_results(results, tmp_path / "wrong.jsonl")
    assert not (tmp_path / "wrong.jsonl").exists()
