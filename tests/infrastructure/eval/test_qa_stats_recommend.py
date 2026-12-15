from __future__ import annotations

import pytest

from backend.infrastructure.eval.qa_eval import (
    BenchmarkItem,
    citation_scores,
    cohens_kappa,
    is_refusal,
    numeric_correct,
    refusal_metrics,
    rubric_coverage,
    score_item,
)
from backend.infrastructure.eval.stats import (
    bootstrap_mean_ci,
    mcnemar_exact,
    paired_bootstrap_diff,
)
from backend.infrastructure.tools.cypher_guard import guard_cypher
from backend.infrastructure.tools.recommend import (
    BASELINE_QUERY,
    DOPED_QUERY,
    ConditionValue,
    hit_at_k,
    rank_candidates,
    recommend,
)


def test_numeric_and_refusal_scoring() -> None:
    assert numeric_correct("It delivers about 233 mAh $g^{-1}$ at 0.1C", 233.0)
    assert numeric_correct("capacity is 150.5 mAh/g", 150.0)  # 0.3% off
    assert not numeric_correct("capacity is 120 mAh/g", 150.0)
    assert is_refusal("There is no sufficient evidence in the corpus.") and is_refusal("知识库中没有相关证据")
    assert not is_refusal("NaNi0.5Mn0.5O2 shows 150 mAh/g")


def test_score_item_by_category() -> None:
    numeric = BenchmarkItem(id="a", category="numeric", question="q", expected_value=130, expected_papers=["P1"])
    assert score_item(numeric, "130 mAh/g", ["P1"])["correct"] is True
    assert score_item(numeric, "I cannot answer", [])["correct"] is False
    trap = BenchmarkItem(id="b", category="unanswerable", question="q", answerable=False)
    assert score_item(trap, "No relevant evidence found.")["correct"] is True
    assert score_item(trap, "It is 99 mAh/g")["correct"] is False  # hallucinated answer
    items = BenchmarkItem(id="c", category="aggregate", question="q", expected_items=["NVP", "NFPP"])
    assert score_item(items, "nvp and NFPP", [])["correct"] is True
    assert score_item(items, "only NVP", [])["item_recall"] == 0.5
    rubric = BenchmarkItem(id="d", category="mechanism", question="q", rubric=["phase transition|P2-O2", "Mg|magnesium"])
    assert score_item(rubric, "Mg pillars suppress the P2-O2 transition", [])["rubric"] == 1.0
    assert rubric_coverage("nothing", ["x"]) == 0.0


def test_citation_and_refusal_metrics_and_kappa() -> None:
    assert citation_scores(["P1", "P2"], ["P1"]) == {"citation_precision": 0.5, "citation_recall": 1.0}
    items = [
        BenchmarkItem(id="1", category="numeric", question="q", answerable=False),
        BenchmarkItem(id="2", category="numeric", question="q", answerable=False),
        BenchmarkItem(id="3", category="numeric", question="q"),
    ]
    assert refusal_metrics(items, [True, False, True]) == {"refusal_precision": 0.5, "refusal_recall": 0.5}
    assert cohens_kappa([True, False, True, False], [True, False, True, False]) == 1.0
    assert abs(cohens_kappa([True, True, False, False], [True, False, True, False])) < 1e-9
    with pytest.raises(ValueError):
        cohens_kappa([], [])


def test_stats() -> None:
    mean, low, high = bootstrap_mean_ci([1, 0, 1, 1, 0, 1, 1, 1], iterations=500)
    assert low <= mean <= high
    result = mcnemar_exact([True] * 10 + [False] * 2, [False] * 10 + [False] * 2)
    assert result["only_a"] == 10 and result["only_b"] == 0 and result["p_value"] < 0.01
    assert mcnemar_exact([True], [True])["p_value"] == 1.0
    diff, low, high = paired_bootstrap_diff([1, 1, 1, 0], [0, 0, 1, 0], iterations=200)
    assert diff == 0.5 and low <= diff <= high
    with pytest.raises(ValueError):
        mcnemar_exact([True], [True, False])


def _row(dopant: str, value: float, paper: str, year: int = 2022) -> dict:
    return {"dopant": dopant, "value": value, "paper_id": paper, "year": year, "material": f"{dopant}-NNMO", "evidence": [f"{value}%"]}


def test_rank_candidates_discounts_thin_evidence_and_respects_holdout() -> None:
    doped = [
        _row("Ti", 90, "P1"), _row("Ti", 92, "P2"), _row("Ti", 88, "P3"),
        _row("Mg", 95, "P4"),  # single paper: excluded by min_papers
        _row("Cu", 80, "P5"), _row("Cu", 82, "P6"),
        _row("Zr", 99, "P7", year=2025), _row("Zr", 98, "P8", year=2025),
    ]
    baseline = [{"value": 70}, {"value": 72}]
    ranked = rank_candidates(doped, baseline)
    assert [c.dopant for c in ranked] == ["Zr", "Ti", "Cu"]
    assert ranked[1].improvement == 19.0 and ranked[1].n_papers == 3 and ranked[1].evidence[0]["value"] == 92
    hidden = rank_candidates(doped, baseline, before_year=2025)
    assert [c.dopant for c in hidden] == ["Ti", "Cu"]  # Zr only exists after the cutoff
    assert hit_at_k([c.dopant for c in hidden], {"Zr"}, 3) == 0.0
    assert hit_at_k([c.dopant for c in ranked], {"Zr"}, 1) == 1.0
    lower_better = rank_candidates(doped, baseline, higher_is_better=False)
    assert lower_better[0].dopant == "Cu"


def test_recommend_fails_closed_before_reading_v2_graph() -> None:
    guard_cypher(DOPED_QUERY, trusted_parameters=True)
    guard_cypher(BASELINE_QUERY, trusted_parameters=True)

    class Reader:
        def __init__(self) -> None:
            self.calls = 0

        def read(self, cypher: str, parameters=None, *, timeout_s: float = 10.0):  # type: ignore[no-untyped-def]
            self.calls += 1
            assert parameters["property"] == "capacity_retention"
            is_doped_query = "DOPED_WITH" in cypher and "NOT" not in cypher
            rows = [_contract_row("Ti", 90, "P1"), _contract_row("Ti", 91, "P2")]
            return rows if is_doped_query else [_contract_row(None, 70, "B1"), _contract_row(None, 72, "B2")]

    reader = Reader()
    result = recommend(
        reader, family="layered_oxide", property_name="capacity_retention", property_unit="%",
        conditions={"c_rate": ConditionValue(1, "C")},
    )
    assert reader.calls == 0
    assert result["status"] == "not_rankable"
    assert result["reason"] == "modification_provenance_unavailable"
    assert result["candidates"] == []
    assert "not a prediction of a new material" in result["disclaimer"]


def test_temporal_holdout_filters_both_candidates_and_baselines_and_unknown_years() -> None:
    doped = [
        _row("Ti", 90, "old1", year=2023), _row("Ti", 92, "old2", year=2024),
        _row("Ti", 0, "future", year=2025),
        _row("Ti", 0, "unknown", year=None),
        _row("Cu", 999, "unknown1", year=None),
        _row("Cu", 999, "unknown2", year=None),
    ]
    baselines = [
        {"value": 70, "year": 2023}, {"value": 72, "year": 2024},
        {"value": 150, "year": 2025}, {"value": 150, "year": None},
    ]
    ranked = rank_candidates(doped, baselines, before_year=2025)
    assert [candidate.dopant for candidate in ranked] == ["Ti"]
    assert ranked[0].baseline_median == 71
    assert ranked[0].improvement == 20
    assert {row["paper_id"] for row in ranked[0].evidence} == {"old1", "old2"}


def test_candidate_ranking_drops_nonfinite_values_and_missing_paper_ids() -> None:
    doped = [_row("Ti", 90, "P1"), _row("Ti", 92, "P2"),
             _row("Ti", float("nan"), "P3"), _row("Ti", float("inf"), "P4"),
             _row("Ti", 500, None)]
    ranked = rank_candidates(doped, [{"value": 70}, {"value": float("inf")}])
    assert len(ranked) == 1 and ranked[0].n_papers == 2
    assert ranked[0].n_measurements == 2 and ranked[0].baseline_median == 70
    assert ranked[0].median_value == 91


def test_recommend_applies_cutoff_in_queries_before_result_limit() -> None:
    for cypher in (DOPED_QUERY, BASELINE_QUERY):
        assert "$before_year" in cypher
        assert "p.year < $before_year" in cypher
        assert cypher.index("p.year < $before_year") < cypher.index("LIMIT")

    class Reader:
        calls = 0

        def read(self, *args, **kwargs):
            self.calls += 1
            return []

    reader = Reader()
    result = recommend(
        reader, family="layered_oxide", property_name="capacity_retention", property_unit="%",
        conditions={"c_rate": ConditionValue(1, "C")}, before_year=2025,
    )
    assert reader.calls == 0
    assert result["reason"] == "modification_provenance_unavailable"


def _contract_row(dopant: str | None, value: float, paper_id: str) -> dict:
    sample_id = f"{paper_id}:sample-1"
    row = {
        **_row(dopant, value, paper_id),
        "dopant": dopant,
        "family": "layered_oxide",
        "property": "capacity_retention",
        "unit": "%",
        "sample_id": sample_id,
        "c_rate": 1,
        "condition_units": {"c_rate": "C"},
    }
    if dopant:
        row["modification_provenance"] = {
            "status": "verified", "paper_id": paper_id, "sample_id": sample_id,
            "dopant": dopant, "chunk_id": f"{paper_id}:chunk-1",
            "quote": f"{sample_id} was doped with {dopant}", "grounding_status": "pass",
        }
    else:
        row["control_provenance"] = {
            "status": "explicit_undoped", "paper_id": paper_id, "sample_id": sample_id,
            "chunk_id": f"{paper_id}:chunk-1", "quote": f"{sample_id} is the undoped control",
            "grounding_status": "pass",
        }
    return row
