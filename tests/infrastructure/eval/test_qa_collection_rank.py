"""Explicit collection answer contracts; free-text recall is not set/rank scoring."""

from __future__ import annotations

import json
import math

import pytest

from backend.infrastructure.eval.qa_eval import BenchmarkItem, score_item
from backend.infrastructure.eval.qa_runner import (
    SystemAnswer,
    load_benchmark,
    run_benchmark,
    save_results,
    summarize,
)


def _set(expected: list[str]) -> BenchmarkItem:
    return BenchmarkItem(id="set", category="aggregate", question="Which cathodes?",
                         answer_format="set", expected_items=expected)


def _rank(expected: list[list[str]] | None) -> BenchmarkItem:
    return BenchmarkItem(id="rank", category="aggregate", question="Rank the cathodes.",
                         answer_format="rank", expected_ranking=expected)


def test_set_precision_penalizes_extra_items_while_recall_remains_complete() -> None:
    scores = score_item(_set(["NVP", "NFPP"]), '{"items":["NVP","NFPP","wrong"]}')
    assert scores["scored"] is True and scores["set_scored"] is True
    assert scores["set_precision"] == pytest.approx(2 / 3)
    assert scores["set_recall"] == 1.0 and scores["set_f1"] == pytest.approx(0.8)
    assert scores["correct"] is False


def test_set_duplicates_are_deduplicated_without_extra_credit() -> None:
    scores = score_item(_set(["NVP", "nvp", "NFPP"]), '{"items":["nvp","NVP","WRONG","wrong"]}')
    assert scores["set_precision"] == scores["set_recall"] == scores["set_f1"] == 0.5
    assert scores["set_expected_duplicates"] == 1 and scores["set_predicted_duplicates"] == 2
    assert scores["correct"] is False


@pytest.mark.parametrize(("expected", "answer", "precision", "recall", "f1", "correct"), [
    ([], '{"items":[]}', 1.0, 1.0, 1.0, True),
    ([], '{"items":["wrong"]}', 0.0, 1.0, 0.0, False),
    (["NVP"], '{"items":[]}', 1.0, 0.0, 0.0, False),
])
def test_explicit_empty_sets_have_defined_scores(expected, answer, precision, recall, f1, correct) -> None:
    scores = score_item(_set(expected), answer)
    assert (scores["set_precision"], scores["set_recall"], scores["set_f1"]) == (precision, recall, f1)
    assert scores["correct"] is correct and scores["scored"] is True


def test_collection_identity_is_exact_and_does_not_match_substrings() -> None:
    scores = score_item(_set(["V", "Na3V2(PO4)3"]), '{"items":["NVP","Na3V2PO43"]}')
    assert scores["set_f1"] == 0.0
    assert score_item(_set(["NVP"]), '```json\n{"items":[" nvp "]}\n```')["set_f1"] == 1.0


@pytest.mark.parametrize("answer", [
    "NVP and NFPP", '["NVP","NFPP"]', 'Answer: {"items":["NVP"]}',
    '{"items":["NVP"],"explanation":"also NFPP"}', '{"items":[""]}',
    '{"items":[12]}', '{"items":["NVP"],"items":["NFPP"]}',
])
def test_ambiguous_or_malformed_set_answers_are_unscored(answer: str) -> None:
    scores = score_item(_set(["NVP", "NFPP"]), answer)
    assert scores["scored"] is False and scores["set_scored"] is False
    assert scores["unscored_reason"] and "set_f1" not in scores


def test_unordered_legacy_items_are_not_inferred_to_be_a_rank() -> None:
    item = BenchmarkItem(id="old", category="aggregate", question="Rank these.", expected_items=["A", "B"])
    scores = score_item(item, "B then A")
    assert scores["correct"] is True and scores["item_recall"] == 1.0  # legacy proxy preserved
    assert scores["set_scored"] is False and scores["rank_scored"] is False
    assert scores["collection_unscored_reason"] == "legacy_free_text_recall_only"
    assert "kendall_tau_b" not in scores


@pytest.mark.parametrize(("actual", "tau", "correct"), [
    ([["A"], ["B"], ["C"]], 1.0, True),
    ([["C"], ["B"], ["A"]], -1.0, False),
    ([["A"], ["C"], ["B"]], 1 / 3, False),
])
def test_rank_preserves_order_instead_of_scoring_only_membership(actual, tau, correct) -> None:
    scores = score_item(_rank([["A"], ["B"], ["C"]]), json.dumps({"ranking": actual}))
    assert scores["set_f1"] == 1.0 and scores["rank_scored"] is True
    assert scores["kendall_tau_b"] == pytest.approx(tau) and scores["correct"] is correct


def test_rank_tau_b_handles_expected_and_predicted_ties() -> None:
    expected = [["A", "B"], ["C"]]
    scores = score_item(_rank(expected), '{"ranking":[["B","A"],["C"]]}')
    assert scores["kendall_tau_b"] == 1.0 and scores["rank_exact_match"] is True
    split_tie = score_item(_rank(expected), '{"ranking":[["A"],["B"],["C"]]}')
    assert split_tie["kendall_tau_b"] == pytest.approx(math.sqrt(2 / 3))
    assert split_tie["correct"] is False


@pytest.mark.parametrize("actual", [[["A"], ["B"]], [["A"], ["B"], ["C"], ["wrong"]]])
def test_missing_or_extra_rank_members_reduce_set_scores_and_do_not_create_intersection_tau(actual) -> None:
    scores = score_item(_rank([["A"], ["B"], ["C"]]), json.dumps({"ranking": actual}))
    assert scores["scored"] is True and scores["correct"] is False and scores["set_f1"] < 1
    assert scores["rank_scored"] is False and scores["kendall_tau_b"] is None
    assert scores["rank_unscored_reason"] == "membership_mismatch"


@pytest.mark.parametrize("answer", [
    '{"ranking":["A","B"]}', '{"ranking":[["A"],["A","B"]]}',
    '{"ranking":[["A","a"],["B"]]}', '{"ranking":[[],["A"],["B"]]}',
])
def test_invalid_or_duplicate_rank_assignments_are_unscored(answer: str) -> None:
    scores = score_item(_rank([["A"], ["B"]]), answer)
    assert scores["scored"] is False and scores["rank_scored"] is False
    assert scores["unscored_reason"] and "set_f1" not in scores


@pytest.mark.parametrize("expected", [None, [["A"], ["a"]], [[]]])
def test_missing_or_ambiguous_reference_ranking_is_unscored(expected) -> None:
    scores = score_item(_rank(expected), '{"ranking":[["A"]]}')
    assert scores["scored"] is False and scores["unscored_reason"].startswith("reference_")


@pytest.mark.parametrize("expected", [[], [["A"]], [["A", "B"]]])
def test_no_comparable_pairs_has_exact_match_but_no_undefined_tau(expected) -> None:
    scores = score_item(_rank(expected), json.dumps({"ranking": expected}))
    assert scores["scored"] is True and scores["correct"] is True
    assert scores["rank_scored"] is False and scores["kendall_tau_b"] is None
    assert scores["rank_unscored_reason"] == "no_comparable_pairs"


def test_runner_injects_only_explicit_format_and_separates_unscored_accuracy(tmp_path) -> None:
    items = [_set(["NVP"]), _rank([["A"], ["B"]]),
             BenchmarkItem(id="old", category="numeric", question="Legacy question", expected_value=4)]

    class System:
        name = "local_contract_fixture"

        def __init__(self):
            self.questions = []

        def answer(self, question):
            self.questions.append(question)
            return SystemAnswer(['{"items":["NVP"]}', "A then B", "4"][len(self.questions) - 1])

    system = System()
    results = run_benchmark(items, system)
    assert '"items"' in system.questions[0] and '"ranking"' in system.questions[1]
    assert "NVP" not in system.questions[0] and system.questions[2] == "Legacy question"
    assert results[1].scores["scored"] is False
    summary = summarize(items, results)
    assert summary["accuracy"] == pytest.approx(0.6667)
    assert summary["scored_accuracy"] == 1.0 and summary["scored_n"] == 2 and summary["unscored_n"] == 1
    assert summary["scoring_coverage"] == pytest.approx(0.6667)
    assert summary["collection_metrics"]["set"]["eligible_n"] == 2
    assert summary["collection_metrics"]["set"]["scored_n"] == 1
    assert summary["collection_metrics"]["rank"]["scored_n"] == 0
    save_results(results, tmp_path / "local_results.jsonl")
    saved = [json.loads(row) for row in (tmp_path / "local_results.jsonl").read_text().splitlines()]
    assert saved[1]["scores"]["scored"] is False and saved[1]["scores"]["unscored_reason"]


def test_new_jsonl_contract_round_trips_without_inferring_legacy_ranking(tmp_path) -> None:
    path = tmp_path / "synthetic_schema.jsonl"
    explicit = _rank([["A", "B"], ["C"]])
    legacy = BenchmarkItem(id="legacy", category="aggregate", question="Rank this", expected_items=["C", "B", "A"])
    path.write_text(explicit.model_dump_json() + "\n" + legacy.model_dump_json() + "\n")
    loaded = load_benchmark(path)
    assert loaded[0].answer_format == "rank" and loaded[0].expected_ranking == [["A", "B"], ["C"]]
    assert loaded[1].answer_format is None and loaded[1].expected_ranking is None


def test_numeric_condition_semantics_remain_explicitly_unimplemented() -> None:
    item = BenchmarkItem(id="conditions", category="numeric", question="Capacity at 1C?",
                         expected_value=100, expected_unit="mAh/g")
    result = score_item(item, "100 mAh/g at 5C")
    assert result["correct"] is True and result["conditions_checked"] is False
    assert result["condition_semantic_scoring"] == "not_implemented"


def test_refusal_and_system_failure_are_not_counted_as_parsed_collections() -> None:
    item = _set(["NVP"])
    refusal = score_item(item, "No evidence is available.")
    assert refusal["correct"] is False and refusal["scored"] is True
    assert refusal["set_scored"] is False and refusal["collection_unscored_reason"] == "refusal"

    class Broken:
        name = "broken"

        def answer(self, question):
            raise TimeoutError("offline")

    result = run_benchmark([item], Broken())[0]
    assert result.error.startswith("TimeoutError") and result.correct is False
    assert result.scores["scored"] is False and result.scores["unscored_reason"] == "system_error"
