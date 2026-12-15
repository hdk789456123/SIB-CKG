"""Evidence-grounded doping-strategy ranking (plan v2, R4b / ADR-12).

Output is a *candidate ranking from published evidence*, never a materials discovery claim:
every candidate is a dopant that already appears in the literature for the family, with
the reported values, the papers and verbatim quotes behind them, and (optionally) a model
prediction with an interval. Candidates are ordered by the median improvement over
undoped materials of the same family, discounted for thin evidence.
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

SUPPORTED_FAMILIES = frozenset({"layered_oxide", "polyanion", "pba"})
PROPERTY_UNITS = {"specific_capacity": "mAh/g", "capacity_retention": "%"}
CONDITION_UNITS = {
    "c_rate": "C",
    "current_density_mA_g": "mA/g",
    "voltage_low_V": "V",
    "voltage_high_V": "V",
    "temperature_C": "°C",
    "cycle_number": "cycle",
}

# These v2.0 queries are retained for read-only guard/cutoff regression checks. They are
# unsafe for recommendation because DOPED_WITH lives on shared Material nodes and absence
# of that edge is not evidence of an explicit undoped control. recommend() fails closed
# until the graph exposes paper-scoped, grounded modification and control observations.
DOPED_QUERY = """MATCH (m:Material)-[:DOPED_WITH]->(d:Element)
WHERE ($family IS NULL OR m.family = $family)
MATCH (m)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property})
WHERE ($min_cycles IS NULL OR x.cycle_number >= $min_cycles)
OPTIONAL MATCH (x)-[s:SUPPORTED_BY]->(e:Evidence)-[:FROM]->(p:Publication)
WITH d, m, x, e, p, s
WHERE ($before_year IS NULL OR p.year < $before_year)
RETURN d.symbol AS dopant, m.label AS material, m.family AS family, x.property AS property,
       x.value AS value, x.unit AS unit, x.current_density_mA_g AS current_density_mA_g,
       x.c_rate AS c_rate, x.voltage_low_V AS voltage_low_V, x.voltage_high_V AS voltage_high_V,
       x.temperature_C AS temperature_C, x.cycle_number AS cycle_number,
       {c_rate: 'C', current_density_mA_g: 'mA/g', voltage_low_V: 'V', voltage_high_V: 'V',
        temperature_C: '°C', cycle_number: 'cycle'} AS condition_units,
       coalesce(x.paper_id, p.pub_id) AS paper_id, p.year AS year,
       coalesce(s.quote, CASE WHEN size(e.quotes) = 1 THEN e.quotes[0] END) AS evidence LIMIT 2000"""

BASELINE_QUERY = """MATCH (m:Material)
WHERE ($family IS NULL OR m.family = $family) AND NOT (m)-[:DOPED_WITH]->()
MATCH (m)-[:HAS_MEASUREMENT]->(x:Measurement {property: $property})
WHERE ($min_cycles IS NULL OR x.cycle_number >= $min_cycles)
OPTIONAL MATCH (x)-[:SUPPORTED_BY]->(:Evidence)-[:FROM]->(p:Publication)
WITH DISTINCT x, p, m.family AS family
WHERE ($before_year IS NULL OR p.year < $before_year)
RETURN family AS family, x.property AS property, x.unit AS unit, x.value AS value,
       coalesce(x.paper_id, p.pub_id) AS paper_id,
       p.year AS year, x.current_density_mA_g AS current_density_mA_g, x.c_rate AS c_rate,
       x.voltage_low_V AS voltage_low_V, x.voltage_high_V AS voltage_high_V,
       x.temperature_C AS temperature_C, x.cycle_number AS cycle_number,
       {c_rate: 'C', current_density_mA_g: 'mA/g', voltage_low_V: 'V', voltage_high_V: 'V',
        temperature_C: '°C', cycle_number: 'cycle'} AS condition_units LIMIT 2000"""

DISCLAIMER = (
    "Candidate ranking from published evidence and statistics; not a prediction of a new material. "
    "Values come from different papers and conditions and require experimental verification."
)


@dataclass
class Candidate:
    dopant: str
    n_measurements: int
    n_papers: int
    median_value: float
    baseline_median: float | None
    improvement: float | None
    score: float
    evidence: list[dict[str, Any]] = field(default_factory=list)
    prediction: dict[str, float] | None = None


@dataclass(frozen=True)
class ConditionValue:
    value: object
    unit: str | None


@dataclass(frozen=True)
class RecommendationTarget:
    family: str | None
    property_name: str | None
    property_unit: str | None
    conditions: Mapping[str, ConditionValue]


@dataclass
class ConditionMatchedRanking:
    rankable: bool
    reason: str | None = None
    candidates: list[Candidate] = field(default_factory=list)
    matched_candidate_rows: int = 0
    matched_baseline_rows: int = 0
    excluded_candidate_rows: dict[str, int] = field(default_factory=dict)
    excluded_baseline_rows: dict[str, int] = field(default_factory=dict)


def _quotes(raw: Any) -> str:
    if isinstance(raw, list):
        return " | ".join(str(item) for item in raw)[:300]
    return str(raw or "")[:300]


def _eligible_rows(rows: list[dict[str, Any]], before_year: int | None) -> list[dict[str, Any]]:
    eligible = []
    for row in rows:
        try:
            value = float(row["value"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(value) or isinstance(row["value"], bool):
            continue
        if before_year is not None:
            # Unknown years cannot establish that a paper predates the holdout.
            try:
                year = float(row.get("year"))
            except (TypeError, ValueError, OverflowError):
                continue
            if not math.isfinite(year) or not year.is_integer() or not 0 < year < before_year:
                continue
        eligible.append({**row, "value": value})
    return eligible


def rank_candidates(
    doped_rows: list[dict[str, Any]],
    baseline_rows: list[dict[str, Any]],
    *,
    higher_is_better: bool = True,
    min_papers: int = 2,
    max_evidence: int = 3,
    before_year: int | None = None,
) -> list[Candidate]:
    """Hide cutoff/newer and unknown years in both candidate and baseline evidence."""
    if min_papers < 1 or max_evidence < 1:
        raise ValueError("min_papers and max_evidence must be positive")
    rows = [r for r in _eligible_rows(doped_rows, before_year) if r.get("paper_id") and r.get("dopant")]
    baseline_values = [r["value"] for r in _eligible_rows(baseline_rows, before_year)]
    baseline = statistics.median(baseline_values) if baseline_values else None
    by_dopant: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_dopant[str(row["dopant"])].append(row)
    sign = 1.0 if higher_is_better else -1.0
    candidates: list[Candidate] = []
    for dopant, group in by_dopant.items():
        papers = {g.get("paper_id") for g in group}
        if len(papers) < min_papers:
            continue
        median = statistics.median(float(g["value"]) for g in group)
        improvement = sign * (median - baseline) if baseline is not None else None
        base_score = improvement if improvement is not None else sign * median
        score = base_score * math.log1p(len(papers))  # thin evidence is discounted
        ordered = sorted(group, key=lambda g: sign * float(g["value"]), reverse=True)[:max_evidence]
        candidates.append(
            Candidate(
                dopant=dopant,
                n_measurements=len(group),
                n_papers=len(papers),
                median_value=round(median, 3),
                baseline_median=round(baseline, 3) if baseline is not None else None,
                improvement=round(improvement, 3) if improvement is not None else None,
                score=round(score, 3),
                evidence=[
                    {"paper_id": g.get("paper_id"), "value": g["value"], "material": g.get("material"), "quote": _quotes(g.get("evidence"))}
                    for g in ordered
                ],
            )
        )
    return sorted(candidates, key=lambda c: c.score, reverse=True)


def recommendation_target_error(target: RecommendationTarget) -> str | None:
    """Validate the explicit comparison contract without inferring missing conditions."""
    if not target.family:
        return "family_required"
    if target.family not in SUPPORTED_FAMILIES:
        return "unsupported_family"
    if not target.property_name:
        return "property_required"
    expected_property_unit = PROPERTY_UNITS.get(target.property_name)
    if expected_property_unit is None:
        return "unsupported_property"
    if target.property_unit != expected_property_unit:
        return "property_unit_mismatch:request"
    if not isinstance(target.conditions, Mapping) or not target.conditions:
        return "target_conditions_required"

    for name, condition in target.conditions.items():
        expected_unit = CONDITION_UNITS.get(name)
        if expected_unit is None:
            return f"unsupported_condition:{name}"
        if not isinstance(condition, ConditionValue):
            return f"invalid_condition:{name}"
        if condition.unit != expected_unit:
            return f"condition_unit_mismatch:{name}"
        value = condition.value
        if isinstance(value, tuple | list | dict | set):
            return f"unsupported_condition_range:{name}"
        if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(float(value)):
            return f"invalid_condition_value:{name}"
    if (
        "voltage_low_V" in target.conditions
        and "voltage_high_V" in target.conditions
        and float(target.conditions["voltage_low_V"].value) >= float(target.conditions["voltage_high_V"].value)
    ):
        return "invalid_voltage_window"
    if "cycle_number" in target.conditions:
        cycle = float(target.conditions["cycle_number"].value)
        if cycle <= 0 or not cycle.is_integer():
            return "invalid_condition_value:cycle_number"
    return None


def _row_contract_error(row: dict[str, Any], target: RecommendationTarget, side: str) -> str | None:
    family = row.get("family")
    if not family:
        return f"missing_family:{side}"
    if family != target.family:
        return f"family_mismatch:{side}"
    property_name = row.get("property")
    if not property_name:
        return f"missing_property:{side}"
    if property_name != target.property_name:
        return f"property_mismatch:{side}"
    unit = row.get("unit")
    if not unit:
        return f"missing_property_unit:{side}"
    if unit != target.property_unit:
        return f"property_unit_mismatch:{side}"
    if not row.get("paper_id"):
        return f"missing_paper_id:{side}"
    if side == "candidate" and not row.get("dopant"):
        return "missing_dopant:candidate"

    sample_id = row.get("sample_id")
    if not isinstance(sample_id, str) or not sample_id.strip():
        return f"missing_sample_id:{side}"
    if side == "candidate":
        provenance = row.get("modification_provenance")
        if not isinstance(provenance, Mapping):
            return "missing_modification_provenance:candidate"
        if provenance.get("status") != "verified" or provenance.get("grounding_status") != "pass":
            return "modification_provenance_unverified:candidate"
        if provenance.get("paper_id") != row["paper_id"]:
            return "modification_paper_mismatch:candidate"
        if provenance.get("sample_id") != sample_id:
            return "modification_sample_mismatch:candidate"
        if provenance.get("dopant") != row.get("dopant"):
            return "modification_dopant_mismatch:candidate"
        if not str(provenance.get("chunk_id") or "").strip() or not str(provenance.get("quote") or "").strip():
            return "modification_evidence_incomplete:candidate"
    else:
        provenance = row.get("control_provenance")
        if not isinstance(provenance, Mapping):
            return "missing_control_provenance:baseline"
        if provenance.get("status") != "explicit_undoped" or provenance.get("grounding_status") != "pass":
            return "baseline_not_explicitly_undoped:baseline"
        if provenance.get("paper_id") != row["paper_id"]:
            return "control_paper_mismatch:baseline"
        if provenance.get("sample_id") != sample_id:
            return "control_sample_mismatch:baseline"
        if not str(provenance.get("chunk_id") or "").strip() or not str(provenance.get("quote") or "").strip():
            return "control_evidence_incomplete:baseline"

    units = row.get("condition_units")
    if not isinstance(units, Mapping):
        return f"missing_condition_units:{side}"
    for name, condition in target.conditions.items():
        if name not in units:
            return f"missing_condition_unit:{name}:{side}"
        if units[name] != condition.unit:
            return f"condition_unit_mismatch:{name}:{side}"
    return None


def _condition_row_matches(row: dict[str, Any], target: RecommendationTarget) -> tuple[bool, str | None]:
    for name, condition in target.conditions.items():
        raw = row.get(name)
        if raw is None:
            return False, f"missing_condition_value:{name}"
        if isinstance(raw, bool):
            return False, f"invalid_condition_value:{name}"
        try:
            value = float(raw)
        except (TypeError, ValueError, OverflowError):
            return False, f"invalid_condition_value:{name}"
        if not math.isfinite(value):
            return False, f"invalid_condition_value:{name}"
        if not math.isclose(value, float(condition.value), rel_tol=0.0, abs_tol=1e-9):
            return False, f"condition_value_mismatch:{name}"
    return True, None


def rank_condition_matched_candidates(
    doped_rows: list[dict[str, Any]],
    baseline_rows: list[dict[str, Any]],
    *,
    target: RecommendationTarget,
    higher_is_better: bool = True,
    min_papers: int = 2,
    max_evidence: int = 3,
    before_year: int | None = None,
) -> ConditionMatchedRanking:
    """Rank only rows matching an explicit, scalar, unit-bound target comparison.

    Missing values are never wildcards. Target conditions use normalized schema units,
    and range targets or unit conversion are deliberately unsupported. Rows from another
    family/property/unit, or rows with incomplete requested-condition metadata, make the
    comparison non-rankable instead of being silently mixed or imputed.
    """
    target_error = recommendation_target_error(target)
    if target_error:
        return ConditionMatchedRanking(rankable=False, reason=target_error)

    eligible_doped = _eligible_rows(doped_rows, before_year)
    eligible_baseline = _eligible_rows(baseline_rows, before_year)
    for side, rows in (("candidate", eligible_doped), ("baseline", eligible_baseline)):
        for row in rows:
            error = _row_contract_error(row, target, side)
            if error:
                return ConditionMatchedRanking(rankable=False, reason=error)

    matched_doped: list[dict[str, Any]] = []
    matched_baseline: list[dict[str, Any]] = []
    excluded_doped: dict[str, int] = defaultdict(int)
    excluded_baseline: dict[str, int] = defaultdict(int)
    for rows, matched, excluded in (
        (eligible_doped, matched_doped, excluded_doped),
        (eligible_baseline, matched_baseline, excluded_baseline),
    ):
        for row in rows:
            matches, reason = _condition_row_matches(row, target)
            if matches:
                matched.append(row)
            elif reason:
                # Condition values outside the requested target are excluded explicitly.
                # Missing or invalid values are errors, never fallback matches.
                if reason.startswith(("missing_condition_value:", "invalid_condition_value:")):
                    side = "candidate" if rows is eligible_doped else "baseline"
                    return ConditionMatchedRanking(rankable=False, reason=f"{reason}:{side}")
                excluded[reason] += 1

    if not matched_doped:
        return ConditionMatchedRanking(
            rankable=False, reason="no_condition_matched_candidates",
            excluded_candidate_rows=dict(excluded_doped), excluded_baseline_rows=dict(excluded_baseline),
        )
    if not matched_baseline:
        return ConditionMatchedRanking(
            rankable=False, reason="no_condition_matched_baseline",
            matched_candidate_rows=len(matched_doped),
            excluded_candidate_rows=dict(excluded_doped), excluded_baseline_rows=dict(excluded_baseline),
        )

    candidates = rank_candidates(
        matched_doped, matched_baseline, higher_is_better=higher_is_better,
        min_papers=min_papers, max_evidence=max_evidence, before_year=None,
    )
    if not candidates:
        return ConditionMatchedRanking(
            rankable=False, reason="insufficient_candidate_evidence",
            matched_candidate_rows=len(matched_doped), matched_baseline_rows=len(matched_baseline),
            excluded_candidate_rows=dict(excluded_doped), excluded_baseline_rows=dict(excluded_baseline),
        )
    return ConditionMatchedRanking(
        rankable=True, candidates=candidates,
        matched_candidate_rows=len(matched_doped), matched_baseline_rows=len(matched_baseline),
        excluded_candidate_rows=dict(excluded_doped), excluded_baseline_rows=dict(excluded_baseline),
    )


def recommend(
    reader: Any,
    *,
    family: str | None,
    property_name: str | None,
    property_unit: str | None = None,
    conditions: Mapping[str, ConditionValue] | None = None,
    min_cycles: int | None = None,
    higher_is_better: bool = True,
    min_papers: int = 2,
    before_year: int | None = None,
) -> dict[str, Any]:
    """Return no ranking until graph data can prove modification and control provenance.

    The v2.0 graph stores dopant edges on cross-paper shared Material nodes and does not
    represent explicitly undoped controls. The legacy Cypher may remain under test for
    cutoff/guard contracts, but this public entry point must not execute it.
    """
    target = RecommendationTarget(family, property_name, property_unit, conditions or {})
    target_error = recommendation_target_error(target)
    if target_error:
        return {
            "status": "not_rankable", "reason": target_error, "disclaimer": DISCLAIMER,
            "family": family, "property": property_name, "candidates": [],
        }
    # The current v2.0 graph stores dopants on cross-paper shared Material nodes and does
    # not record explicit undoped-control evidence. Reading it could attribute a dopant
    # from one paper to another paper's measurement, or treat missing metadata as a control.
    # Re-enable only after paper-scoped grounded observations are present in the graph and
    # the legacy queries are replaced with that schema.
    return {
        "status": "not_rankable", "reason": "modification_provenance_unavailable",
        "disclaimer": DISCLAIMER, "family": family, "property": property_name,
        "candidates": [],
    }


def hit_at_k(ranked: list[str], truth: set[str], k: int) -> float:
    """1.0 if any of the top-k recommended dopants is in the ground-truth set, else 0.0."""
    return float(bool(set(ranked[:k]) & truth)) if truth else 0.0
