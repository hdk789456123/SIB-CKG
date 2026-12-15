from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.infrastructure.eval.qa_eval import BenchmarkItem
from backend.infrastructure.eval.qa_runner import (
    SystemAnswer,
    compare,
    load_benchmark,
    run_benchmark,
    save_results,
    summarize,
)

ITEMS = [
    BenchmarkItem(id="n1", category="numeric", question="cap of NMCP?", expected_value=130, expected_papers=["P061"]),
    BenchmarkItem(id="n2", category="numeric", question="cap of NVP?", expected_value=117),
    BenchmarkItem(id="u1", category="unanswerable", question="cap of NaXYZ?", answerable=False),
    BenchmarkItem(id="u2", category="unanswerable", question="cap of NaABC?", answerable=False),
]


class Good:
    name = "good"

    def answer(self, question: str) -> SystemAnswer:
        if "NMCP" in question:
            return SystemAnswer("130 mAh/g", ["P061"])
        if "NVP" in question:
            return SystemAnswer("about 117 mAh/g", ["P050"])
        return SystemAnswer("No relevant evidence found.")


class Hallucinator:
    name = "bad"

    def answer(self, question: str) -> SystemAnswer:
        if "NaABC" in question:
            raise TimeoutError("backend timeout")
        return SystemAnswer("It is 99 mAh/g.")


def test_run_and_summarize_scores_refusals_citations_and_errors() -> None:
    good = run_benchmark(ITEMS, Good())
    summary = summarize(ITEMS, good)
    assert summary["accuracy"] == 1.0 and summary["refusal_recall"] == 1.0 and summary["refusal_precision"] == 1.0
    assert summary["by_category"]["numeric"] == {"n": 2, "accuracy": 1.0}  # type: ignore[comparison-overlap]
    assert summary["citation_recall"] == 1.0 and summary["citation_precision"] == 0.5  # P050 was not expected

    bad = run_benchmark(ITEMS, Hallucinator())
    assert [r.correct for r in bad] == [False, False, False, False]
    assert bad[3].error.startswith("TimeoutError") and summarize(ITEMS, bad)["errors"] == 1


def test_compare_requires_identical_question_order_and_reports_paired_stats() -> None:
    good, bad = run_benchmark(ITEMS, Good()), run_benchmark(ITEMS, Hallucinator())
    comparison = compare(good, bad)
    assert comparison["only_a"] == 4 and comparison["only_b"] == 0 and comparison["accuracy_diff_a_minus_b"] == 1.0
    with pytest.raises(ValueError):
        compare(good, list(reversed(bad)))


def test_load_benchmark_filters_split_and_rejects_duplicate_ids(tmp_path: Path) -> None:
    path = tmp_path / "b.jsonl"
    rows = [{"id": "a", "category": "numeric", "question": "q", "split": "dev"}, {"id": "b", "category": "numeric", "question": "q"}]
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    assert [i.id for i in load_benchmark(path, "dev")] == ["a"] and len(load_benchmark(path)) == 2
    path.write_text("\n".join(json.dumps(r) for r in rows + rows[:1]), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        load_benchmark(path)


def test_save_results_round_trip(tmp_path: Path) -> None:
    save_results(run_benchmark(ITEMS[:1], Good()), tmp_path / "r.jsonl")
    assert json.loads((tmp_path / "r.jsonl").read_text().splitlines()[0])["correct"] is True
