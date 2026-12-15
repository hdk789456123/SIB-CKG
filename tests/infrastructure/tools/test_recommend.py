from __future__ import annotations

import pytest

from backend.infrastructure.tools.recommend import (
    ConditionValue,
    RecommendationTarget,
    rank_condition_matched_candidates,
    recommend,
)

TARGET = RecommendationTarget(
    family="layered_oxide",
    property_name="capacity_retention",
    property_unit="%",
    conditions={"c_rate": ConditionValue(1, "C"), "temperature_C": ConditionValue(25, "°C")},
)


def _row(*, value: float, paper: str, dopant: str | None = None, **overrides: object) -> dict:
    sample_id = f"{paper}:sample-1"
    row = {
        "family": "layered_oxide",
        "property": "capacity_retention",
        "unit": "%",
        "value": value,
        "paper_id": paper,
        "year": 2022,
        "dopant": dopant,
        "sample_id": sample_id,
        "c_rate": 1,
        "temperature_C": 25,
        "condition_units": {"c_rate": "C", "temperature_C": "°C"},
        "evidence": f"reported {value}%",
    }
    if dopant:
        row["modification_provenance"] = {
            "status": "verified",
            "paper_id": paper,
            "sample_id": sample_id,
            "dopant": dopant,
            "chunk_id": f"{paper}:chunk-1",
            "quote": f"{sample_id} was doped with {dopant}",
            "grounding_status": "pass",
        }
    else:
        row["control_provenance"] = {
            "status": "explicit_undoped",
            "paper_id": paper,
            "sample_id": sample_id,
            "chunk_id": f"{paper}:chunk-1",
            "quote": f"{sample_id} is the undoped control",
            "grounding_status": "pass",
        }
    row.update(overrides)
    return row


def test_ranks_only_rows_with_matching_explicit_conditions() -> None:
    doped = [
        _row(value=90, paper="P1", dopant="Ti"),
        _row(value=92, paper="P2", dopant="Ti"),
        _row(value=99, paper="P3", dopant="Cu", c_rate=2),
    ]
    baseline = [_row(value=70, paper="B1"), _row(value=72, paper="B2")]

    result = rank_condition_matched_candidates(doped, baseline, target=TARGET)

    assert result.rankable
    assert result.matched_candidate_rows == 2
    assert result.matched_baseline_rows == 2
    assert result.excluded_candidate_rows == {"condition_value_mismatch:c_rate": 1}
    assert result.candidates[0].dopant == "Ti"
    assert result.candidates[0].improvement == 20


@pytest.mark.parametrize(
    ("target", "reason"),
    [
        (RecommendationTarget(None, "capacity_retention", "%", {"c_rate": ConditionValue(1, "C")}), "family_required"),
        (RecommendationTarget("layered_oxide", None, "%", {"c_rate": ConditionValue(1, "C")}), "property_required"),
        (RecommendationTarget("layered_oxide", "capacity_retention", None, {"c_rate": ConditionValue(1, "C")}), "property_unit_mismatch:request"),
        (RecommendationTarget("layered_oxide", "capacity_retention", "%", {}), "target_conditions_required"),
        (
            RecommendationTarget("layered_oxide", "capacity_retention", "%", {"c_rate": ConditionValue((0.5, 1), "C")}),
            "unsupported_condition_range:c_rate",
        ),
    ],
)
def test_invalid_target_is_unrankable(target: RecommendationTarget, reason: str) -> None:
    result = rank_condition_matched_candidates([], [], target=target)
    assert not result.rankable and result.reason == reason


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"family": None}, "missing_family:candidate"),
        ({"family": "pba"}, "family_mismatch:candidate"),
        ({"property": None}, "missing_property:candidate"),
        ({"unit": "mAh/g"}, "property_unit_mismatch:candidate"),
        ({"condition_units": {"c_rate": "mA/g", "temperature_C": "°C"}}, "condition_unit_mismatch:c_rate:candidate"),
    ],
)
def test_invalid_rows_do_not_mix_comparison_contracts(overrides: dict, reason: str) -> None:
    result = rank_condition_matched_candidates(
        [_row(value=90, paper="P1", dopant="Ti", **overrides)],
        [_row(value=70, paper="B1"), _row(value=72, paper="B2")],
        target=TARGET,
    )
    assert not result.rankable and result.reason == reason


def test_missing_requested_condition_value_is_unrankable() -> None:
    incomplete = _row(value=90, paper="P1", dopant="Ti")
    del incomplete["temperature_C"]
    result = rank_condition_matched_candidates(
        [incomplete], [_row(value=70, paper="B1")], target=TARGET,
    )
    assert not result.rankable
    assert result.reason == "missing_condition_value:temperature_C:candidate"


def test_missing_baseline_condition_is_unrankable_even_when_candidate_matches() -> None:
    baseline = _row(value=70, paper="B1")
    del baseline["c_rate"]
    result = rank_condition_matched_candidates(
        [_row(value=90, paper="P1", dopant="Ti")], [baseline], target=TARGET,
    )
    assert not result.rankable
    assert result.reason == "missing_condition_value:c_rate:baseline"


@pytest.mark.parametrize(
    ("side", "overrides", "reason"),
    [
        ("candidate", {"modification_provenance": None}, "missing_modification_provenance:candidate"),
        ("candidate", {"modification_provenance": {"status": "unverified"}},
         "modification_provenance_unverified:candidate"),
        ("candidate", {"modification_provenance": {"status": "verified", "paper_id": "OTHER",
                                                       "sample_id": "P1:sample-1", "dopant": "Ti",
                                                       "chunk_id": "c", "quote": "q",
                                                       "grounding_status": "pass"}},
         "modification_paper_mismatch:candidate"),
        ("candidate", {"modification_provenance": {"status": "verified", "paper_id": "P1",
                                                       "sample_id": "OTHER", "dopant": "Ti",
                                                       "chunk_id": "c", "quote": "q",
                                                       "grounding_status": "pass"}},
         "modification_sample_mismatch:candidate"),
        ("candidate", {"modification_provenance": {"status": "verified", "paper_id": "P1",
                                                       "sample_id": "P1:sample-1", "dopant": "Co",
                                                       "chunk_id": "c", "quote": "q",
                                                       "grounding_status": "pass"}},
         "modification_dopant_mismatch:candidate"),
        ("baseline", {"control_provenance": None}, "missing_control_provenance:baseline"),
        ("baseline", {"control_provenance": {"status": "unknown"}},
         "baseline_not_explicitly_undoped:baseline"),
        ("baseline", {"control_provenance": {"status": "explicit_undoped", "paper_id": "OTHER",
                                                "sample_id": "B1:sample-1", "chunk_id": "c",
                                                "quote": "q", "grounding_status": "pass"}},
         "control_paper_mismatch:baseline"),
    ],
)
def test_candidate_and_control_rows_require_grounded_same_paper_sample_provenance(
    side: str, overrides: dict, reason: str,
) -> None:
    candidate = _row(value=90, paper="P1", dopant="Ti")
    baseline = _row(value=70, paper="B1")
    target_rows = candidate if side == "candidate" else baseline
    target_rows.update(overrides)

    result = rank_condition_matched_candidates([candidate], [baseline], target=TARGET)

    assert not result.rankable
    assert result.reason == reason


def test_recommend_rejects_missing_target_before_querying() -> None:
    class Reader:
        calls = 0

        def read(self, *args, **kwargs):
            self.calls += 1
            return []

    reader = Reader()
    result = recommend(reader, family="layered_oxide", property_name="capacity_retention")
    assert reader.calls == 0
    assert result["status"] == "not_rankable"
    assert result["reason"] == "property_unit_mismatch:request"

