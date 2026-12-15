"""Source-isolated interval calibration preparation and pure numerical helpers.

Preparation never fits a model or inspects a target to choose a split. Its output is a
retrospective protocol candidate, not a new blind test or a coverage guarantee. Numerical
calibration describes residuals against supplied values, not experimental correctness.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import statistics
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from numbers import Real
from typing import Any

from backend.infrastructure.graph.formula import ELEMENTS

POLICY_VERSION = "r3b_calibration_preparation_v1"
CANDIDATE_STATUS = {
    "protocol_status": "retrospective_protocol_candidate",
    "artifact_status": "candidate_only",
    "quality_certified": False,
    "gpu_training_authorized": False,
    "training_performed": False,
    "calibration_performed": False,
    "new_blind_test": False,
}
GENERIC_FEATURE_COLUMNS = (
    "feature:family_layered_oxide", "feature:family_polyanion", "feature:family_pba",
    "feature:family_other_oxide", "feature:family_other", "feature:struct_P2",
    "feature:struct_O3", "feature:struct_P3", "feature:struct_NASICON",
    "feature:struct_tunnel", "feature:n_dopants", "feature:has_composite",
    "feature:log_current_density", "feature:c_rate", "feature:voltage_low_V",
    "feature:voltage_high_V", "feature:log_cycle_number", "feature:temperature_C",
)
SOURCE_ANCHOR_FIELDS = (
    "training_row_position", "source_run_dir", "source_prediction_row",
    "source_paper_run_dir", "source_record_position", "chunk_id", "extraction_run_id",
)
SOURCE_SHA_FIELDS = ("source_sha256", "pdf_sha256", "source_pdf_sha256")
_SHA256 = re.compile(r"[0-9a-fA-F]{64}\Z")


def canonical_sha256(value: Any) -> str:
    """Hash canonical JSON separately from the full input-file byte digest."""
    return hashlib.sha256(json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _identity(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value.strip()


def _source_sha(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value.strip()):
        raise ValueError(f"{field} must be a SHA256 hex digest")
    return value.strip().lower()


@dataclass(frozen=True)
class SplitConfig:
    seed: int = 0
    fit_fraction: float = 0.6
    calibration_fraction: float = 0.2
    test_fraction: float = 0.2
    min_fit_groups: int = 5
    min_calibration_groups: int = 20
    min_test_groups: int = 20
    coverage: float = 0.8

    def validate(self) -> None:
        if type(self.seed) is not int:
            raise ValueError("seed must be an integer")
        fractions = (self.fit_fraction, self.calibration_fraction, self.test_fraction)
        if any(isinstance(x, bool) or not isinstance(x, Real) or not 0 < x < 1 or not math.isfinite(x) for x in fractions):
            raise ValueError("split fractions must be finite and strictly between zero and one")
        if not math.isclose(sum(fractions), 1.0, rel_tol=0, abs_tol=1e-12):
            raise ValueError("split fractions must sum to one")
        for name in ("min_fit_groups", "min_calibration_groups", "min_test_groups"):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ValueError(f"{name} must be a positive integer")
        _coverage(self.coverage)


def _registry_identities(registry: Iterable[Mapping[str, object]]) -> dict[str, str]:
    identities: dict[str, str] = {}
    for row in registry:
        if not isinstance(row, Mapping):
            raise ValueError("registry rows must be objects")
        paper = _identity(row.get("paper_id"), "registry paper_id")
        sha = _source_sha(row.get("sha256"), f"registry {paper} sha256")
        if paper in identities and identities[paper] != sha:
            raise ValueError(f"conflicting registry PDF SHA for {paper}")
        identities[paper] = sha
    if not identities:
        raise ValueError("registry must not be empty")
    return identities


def _source_groups(identities: Mapping[str, str]) -> tuple[dict[str, str], dict[str, dict]]:
    """Connected components of paper and PDF identities; aliases are transitive."""
    parents: dict[str, str] = {}

    def find(value: str) -> str:
        parents.setdefault(value, value)
        while value != parents[value]:
            parents[value] = parents[parents[value]]
            value = parents[value]
        return value

    for paper, sha in sorted(identities.items()):
        left, right = find("paper:" + paper), find("pdf:" + sha)
        parents[max(left, right)] = min(left, right)
    components: dict[str, dict[str, list[str]]] = {}
    for paper, sha in sorted(identities.items()):
        component = components.setdefault(find("paper:" + paper), {"paper_ids": [], "pdf_sha256": []})
        component["paper_ids"].append(paper)
        if sha not in component["pdf_sha256"]:
            component["pdf_sha256"].append(sha)
    paper_groups, groups = {}, {}
    for component in components.values():
        component["pdf_sha256"].sort()
        group_id = "source:" + canonical_sha256(component)
        groups[group_id] = component
        for paper in component["paper_ids"]:
            paper_groups[paper] = group_id
    return paper_groups, groups


def freeze_fit_feature_schema(
    fit_rows: Sequence[Mapping[str, object]], feature_columns: Iterable[str],
) -> dict[str, Any]:
    """Choose elemental columns from fit only; other split values are never read."""
    columns = sorted(set(feature_columns))
    element_columns = []
    for column in columns:
        if column in GENERIC_FEATURE_COLUMNS:
            continue
        if not column.startswith("feature:el_") or column.removeprefix("feature:el_") not in ELEMENTS:
            raise ValueError(f"unknown or forbidden feature column: {column}")
        element_columns.append(column)
    nonzero_elements = set()
    for row in fit_rows:
        for column in columns:
            value = row.get(column)
            if value is None or value == "":
                continue
            if isinstance(value, bool):
                raise ValueError(f"non-numeric fit feature: {column}")
            try:
                number = float(value)
            except (TypeError, ValueError, OverflowError) as error:
                raise ValueError(f"non-numeric fit feature: {column}") from error
            if not math.isfinite(number):
                raise ValueError(f"non-finite fit feature: {column}")
            if column in element_columns and number != 0:
                nonzero_elements.add(column)
    selected_elements = sorted(nonzero_elements)
    return {
        "columns": [*GENERIC_FEATURE_COLUMNS, *selected_elements],
        "fixed_generic_columns": list(GENERIC_FEATURE_COLUMNS),
        "fit_nonzero_element_columns": selected_elements,
        "excluded_element_columns": sorted(set(element_columns) - nonzero_elements),
        "element_selection_scope": "fit rows only; calibration/test feature values are not inspected",
        "unknown_element_policy": (
            "drop element columns not nonzero in fit; do not renormalize retained composition fractions; "
            "this schema alone does not assess out-of-distribution suitability"
        ),
        "unknown_feature_policy": "reject non-element, non-generic feature columns",
        "missing_value_policy": (
            "no imputation is performed; future integration must fit medians on fit only, "
            "with explicit zero fallback for all-missing generic columns"
        ),
        "target_column": "target", "target_as_feature_allowed": False,
        "sample_weight_as_feature_allowed": False,
        "allowed_element_symbols_sha256": canonical_sha256(sorted(ELEMENTS)),
    }


def prepare_calibration_protocol(
    rows: Sequence[Mapping[str, object]], registry: Iterable[Mapping[str, object]],
    gold_paper_ids: Iterable[str], *, config: SplitConfig | None = None,
    feature_columns: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Prepare a source-only split and fit-only schema; do not read any row target."""
    config = config or SplitConfig()
    config.validate()
    identities = _registry_identities(registry)
    gold_ids = {_identity(value, "gold paper_id") for value in gold_paper_ids}
    if not gold_ids:
        raise ValueError("gold paper list must not be empty")
    if missing := gold_ids - identities.keys():
        raise ValueError(f"registry is missing gold PDF identities: {sorted(missing)}")
    gold_hashes = {identities[paper] for paper in gold_ids}
    paper_groups, source_groups = _source_groups(identities)
    memberships, rows_by_id = [], {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("modelling rows must be objects")
        paper = _identity(row.get("paper_id"), "modelling paper_id")
        if paper not in identities:
            raise ValueError(f"registry is missing modelling PDF identity: {paper}")
        sha = identities[paper]
        for field in SOURCE_SHA_FIELDS:
            if field in row and _source_sha(row[field], f"{paper} {field}") != sha:
                raise ValueError(f"modelling PDF SHA conflicts with registry: {paper} {field}")
        anchor = {field: "" if row.get(field) is None else str(row[field]).strip() for field in SOURCE_ANCHOR_FIELDS}
        if not any(anchor[field] for field in ("training_row_position", "source_prediction_row", "source_record_position")):
            raise ValueError(f"modelling row needs a stable source row position: {paper}")
        identity = {"paper_id": paper, "source_sha256": sha, **anchor}
        row_id = "row:" + canonical_sha256(identity)
        if row_id in rows_by_id:
            raise ValueError(f"duplicate modelling source row identity: {paper}")
        rows_by_id[row_id] = row
        reason = "gold_id" if paper in gold_ids else "gold_pdf_alias" if sha in gold_hashes else None
        memberships.append({
            "source_row_id": row_id, "group_id": paper_groups[paper], **identity,
            "split": "excluded" if reason else "unassigned", "exclusion_reason": reason,
        })
    group_ids = {row["group_id"] for row in memberships if row["split"] != "excluded"}
    ordered = sorted(group_ids, key=lambda group: (canonical_sha256({"seed": config.seed, "group_id": group}), group))
    n_calibration = int((Decimal(len(ordered)) * Decimal(str(config.calibration_fraction))).to_integral_value(rounding=ROUND_FLOOR))
    n_test = int((Decimal(len(ordered)) * Decimal(str(config.test_fraction))).to_integral_value(rounding=ROUND_FLOOR))
    n_fit = len(ordered) - n_calibration - n_test
    counts = {"fit": n_fit, "calibration": n_calibration, "test": n_test}
    for split, count in counts.items():
        minimum = getattr(config, "min_" + split + "_groups")
        if count < minimum:
            raise ValueError(f"too few independent {split} groups: {count} < {minimum}")
    assignments = {
        group: "fit" if index < n_fit else "calibration" if index < n_fit + n_calibration else "test"
        for index, group in enumerate(ordered)
    }
    for membership in memberships:
        if membership["split"] != "excluded":
            membership["split"] = assignments[membership["group_id"]]
    memberships.sort(key=lambda row: row["source_row_id"])
    group_members: dict[str, list[dict]] = defaultdict(list)
    for membership in memberships:
        group_members[membership["group_id"]].append(membership)
    groups = [{
        "group_id": group, **source_groups[group], "split": members[0]["split"],
        "rows": len(members), "source_row_ids": sorted(row["source_row_id"] for row in members),
    } for group, members in sorted(group_members.items())]
    if any(len({row["split"] for row in members}) != 1 for members in group_members.values()):
        raise ValueError("one source group was assigned to multiple splits")
    fit_rows = [rows_by_id[row["source_row_id"]] for row in memberships if row["split"] == "fit"]
    if feature_columns is None:
        feature_columns = {key for row in rows for key in row if key.startswith("feature:")}
    feature_schema = freeze_fit_feature_schema(fit_rows, feature_columns)
    return {
        **CANDIDATE_STATUS, "policy_version": POLICY_VERSION,
        "config": asdict(config), "config_sha256": canonical_sha256(asdict(config)),
        "membership_sha256": canonical_sha256(memberships), "memberships": memberships,
        "groups": groups, "feature_schema": feature_schema,
        "excluded_gold_ids": sorted(gold_ids), "excluded_gold_pdf_sha256": sorted(gold_hashes),
        "counts": {
            "input_rows": len(memberships), "independent_groups": len(ordered),
            "split_groups": counts,
            "split_rows": {split: sum(row["split"] == split for row in memberships)
                           for split in ("fit", "calibration", "test", "excluded")},
        },
    }


def _coverage(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not 0 < value < 1 or not math.isfinite(value):
        raise ValueError("coverage must be finite and strictly between zero and one")
    return float(value)


def _numbers(values: Iterable[Real], name: str) -> list[float]:
    if isinstance(values, str | bytes):
        raise ValueError(f"{name} must be a one-dimensional numeric vector")
    try:
        vector = list(values)
    except TypeError as error:
        raise ValueError(f"{name} must be a one-dimensional numeric vector") from error
    if not vector or any(isinstance(value, bool) or not isinstance(value, Real) for value in vector):
        raise ValueError(f"{name} must be a nonempty one-dimensional numeric vector")
    try:
        result = [float(value) for value in vector]
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"{name} must be finite representable numeric values") from error
    if any(not math.isfinite(value) for value in result):
        raise ValueError(f"{name} must be finite")
    return result


def _bounds(lows: Iterable[Real], highs: Iterable[Real]) -> tuple[list[float], list[float]]:
    low, high = _numbers(lows, "lows"), _numbers(highs, "highs")
    if len(low) != len(high):
        raise ValueError("interval vector shapes do not match")
    if any(left > right for left, right in zip(low, high, strict=True)):
        raise ValueError("crossed intervals are not eligible for calibration")
    if any(not math.isfinite(right - left) for left, right in zip(low, high, strict=True)):
        raise ValueError("interval widths must be finite")
    return low, high


def _interval_data(
    targets: Iterable[Real], lows: Iterable[Real], highs: Iterable[Real], groups: Iterable[str],
) -> tuple[list[float], list[float], list[float], list[str]]:
    target = _numbers(targets, "targets")
    low, high = _bounds(lows, highs)
    if isinstance(groups, str | bytes):
        raise ValueError("groups must be a one-dimensional identity vector")
    try:
        group = [_identity(value, "group") for value in groups]
    except TypeError as error:
        raise ValueError("groups must be a one-dimensional identity vector") from error
    if not len(target) == len(low) == len(group):
        raise ValueError("target, interval and group vector shapes do not match")
    return target, low, high, group


def group_worst_residuals(
    targets: Iterable[Real], lows: Iterable[Real], highs: Iterable[Real], groups: Iterable[str],
) -> dict[str, float]:
    """One nonnegative worst interval residual per independent source group."""
    target, low, high, group = _interval_data(targets, lows, highs, groups)
    scores: dict[str, float] = {}
    for value, left, right, identity in zip(target, low, high, group, strict=True):
        residual = max(left - value, value - right, 0.0)
        if not math.isfinite(residual):
            raise ValueError("calibration residual must be finite")
        scores[identity] = max(scores.get(identity, 0.0), residual)
    return dict(sorted(scores.items()))


@dataclass(frozen=True)
class GroupCalibration:
    coverage: float
    n_groups: int
    rank: int
    quantile: float
    group_scores: Mapping[str, float]


def fit_group_calibration(
    targets: Iterable[Real], lows: Iterable[Real], highs: Iterable[Real], groups: Iterable[str],
    *, coverage: float = 0.8, min_groups: int = 20,
) -> GroupCalibration:
    """Finite-sample order statistic on group scores; no real-world guarantee asserted."""
    coverage = _coverage(coverage)
    if type(min_groups) is not int or min_groups < 1:
        raise ValueError("min_groups must be a positive integer")
    scores = group_worst_residuals(targets, lows, highs, groups)
    n_groups = len(scores)
    if n_groups < min_groups:
        raise ValueError(f"too few independent calibration groups: {n_groups} < {min_groups}")
    rank = int((Decimal(n_groups + 1) * Decimal(str(coverage))).to_integral_value(rounding=ROUND_CEILING))
    if rank > n_groups:
        raise ValueError("finite calibration quantile is unavailable: rank exceeds group count")
    return GroupCalibration(coverage, n_groups, rank, sorted(scores.values())[rank - 1], scores)


def apply_group_calibration(
    lows: Iterable[Real], highs: Iterable[Real], calibration: GroupCalibration,
) -> tuple[list[float], list[float]]:
    """Apply the same nonnegative expansion to both sides of each closed interval."""
    low, high = _bounds(lows, highs)
    if not isinstance(calibration, GroupCalibration):
        raise ValueError("calibration must be a GroupCalibration result")
    offset = calibration.quantile
    if isinstance(offset, bool) or not isinstance(offset, Real) or not math.isfinite(offset) or offset < 0:
        raise ValueError("calibration quantile must be finite and nonnegative")
    expanded_low = [value - offset for value in low]
    expanded_high = [value + offset for value in high]
    _bounds(expanded_low, expanded_high)
    return expanded_low, expanded_high


def interval_metrics(
    targets: Iterable[Real], lows: Iterable[Real], highs: Iterable[Real], groups: Iterable[str],
) -> dict[str, float | int]:
    """Closed-interval coverage and width, with rows and source groups distinguished."""
    target, low, high, group = _interval_data(targets, lows, highs, groups)
    covered, widths = [], []
    grouped_covered: dict[str, list[bool]] = defaultdict(list)
    grouped_width: dict[str, list[float]] = defaultdict(list)
    for value, left, right, identity in zip(target, low, high, group, strict=True):
        hit, width = left <= value <= right, right - left
        covered.append(hit)
        widths.append(width)
        grouped_covered[identity].append(hit)
        grouped_width[identity].append(width)
    ordered_widths = sorted(widths)
    middle = len(ordered_widths) // 2
    median_width = ordered_widths[middle]
    if len(ordered_widths) % 2 == 0:
        # statistics.median adds the middle values first, which can overflow even
        # though both finite, nonnegative widths and their midpoint are representable.
        left, right = ordered_widths[middle - 1 : middle + 1]
        median_width = left + (right - left) / 2
    return {
        "rows": len(target), "n_groups": len(grouped_covered),
        "row_coverage": statistics.mean(covered),
        "macro_group_coverage": statistics.mean(statistics.mean(values) for values in grouped_covered.values()),
        "whole_group_coverage": statistics.mean(all(values) for values in grouped_covered.values()),
        "mean_width": statistics.mean(widths), "median_width": median_width,
        "macro_group_mean_width": statistics.mean(statistics.mean(values) for values in grouped_width.values()),
    }
