"""Regression cases for the benchmark generator/scorer answer contract."""

from __future__ import annotations

import pytest

from backend.infrastructure.eval.qa_eval import BenchmarkItem, score_item


def test_aggregate_numeric_answer_uses_expected_value_and_unit() -> None:
    item = BenchmarkItem(
        id="B001", category="aggregate", question="How much does capacity change?",
        expected_value=44.8, expected_unit="mAh/g",
    )
    assert score_item(item, "The capacity drops by 44.8 mAh/g.")["correct"] is True
    assert score_item(item, "The capacity drops by 20 mAh/g.")["correct"] is False


@pytest.mark.parametrize(
    "answer",
    [
        "At 150 cycles this material gives 40 mAh/g.",
        "At 150 mA/g this material gives 40 mAh/g.",
        "The capacity is 40 mAh/g at 150 mA/g.",
        "The capacity is 150 Wh/kg.",
        "The answer is 150.",
    ],
)
def test_numeric_answer_requires_target_value_attached_to_target_unit(answer: str) -> None:
    item = BenchmarkItem(
        id="A001", category="numeric", question="What is the specific capacity?",
        expected_value=150, expected_unit="mAh/g",
    )
    assert score_item(item, answer)["correct"] is False


@pytest.mark.parametrize(
    ("expected", "unit", "answer"),
    [
        (150, "mAh/g", "It delivers about 150.5 mAh $g^{-1}$ at 1C."),
        (150, "mAh/g", "The capacity is 150mAh/g after 40 cycles."),
        (87.7, "%", "It retains 87.7% after 1000 cycles."),
        (87.7, "%", "The retention is 87.7 percent."),
        (3.6, "V", "The average discharge voltage is 3.6 V."),
        (7e-15, "cm2/s", "The diffusion coefficient is 7e-15 cm2/s."),
        (7e-15, "cm2/s", "The diffusion coefficient is 7 × 10^{-15} cm² s⁻¹."),
    ],
)
def test_numeric_answer_accepts_normalized_scientific_quantity(
    expected: float, unit: str, answer: str,
) -> None:
    item = BenchmarkItem(
        id="A001", category="numeric", question="What is the reported value?",
        expected_value=expected, expected_unit=unit,
    )
    assert score_item(item, answer)["correct"] is True


def test_diffusion_exponent_is_not_scored_as_the_quantity_value() -> None:
    item = BenchmarkItem(
        id="A001", category="numeric", question="What is the diffusion coefficient?",
        expected_value=15, expected_unit="cm2/s",
    )
    assert score_item(item, "The diffusion coefficient is 7 × 10^{-15} cm2/s.")["correct"] is False


def test_unitless_numeric_items_keep_legacy_value_scoring() -> None:
    item = BenchmarkItem(id="old", category="numeric", question="How much?", expected_value=130)
    assert score_item(item, "The answer is 130.")["correct"] is True


@pytest.mark.parametrize("cited", [[], ["P999"], ["P101", "P999"]])
def test_multihop_publication_answer_requires_matching_citations(cited: list[str]) -> None:
    # Existing candidate CSVs still carry the material as expected_items.
    item = BenchmarkItem(
        id="E001", category="multihop", question="Which publication reports this?",
        expected_items=["Na3V2(PO4)3"], expected_papers=["P101"],
    )
    assert score_item(item, "Na3V2(PO4)3", cited)["correct"] is False


def test_multihop_publication_answer_does_not_require_repeating_material() -> None:
    item = BenchmarkItem(
        id="E001", category="multihop", question="Which publication reports this?",
        expected_items=["Na3V2(PO4)3"], expected_papers=["P101"],
    )
    result = score_item(item, "It was reported in the cited publication.", iter(["P101"]))
    assert result["correct"] is True
    assert result["citation_precision"] == result["citation_recall"] == 1.0


def test_multihop_item_without_reference_papers_cannot_pass_vacuously() -> None:
    item = BenchmarkItem(id="E001", category="multihop", question="Which publication?")
    assert score_item(item, "This publication.")["correct"] is False
