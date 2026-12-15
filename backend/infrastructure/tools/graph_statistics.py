"""Complete-snapshot descriptive statistics with explicit measurement membership."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from decimal import Decimal

from langchain_core.documents import Document

AGGREGATE_SCHEMA = "graph_family_statistics_v1"
AGGREGATE_FIELDS = {
    "aggregate_schema",
    "family",
    "property",
    "unit",
    "n",
    "mean",
    "min",
    "max",
    "source_rows",
}


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("aggregate_value_not_finite_number")
    return value


def descriptive(values):
    values = [_number(v) for v in values]
    if not values:
        raise ValueError("aggregate_members_empty")
    # Decimal avoids overflow from a naive sum of otherwise finite values.
    mean = float(sum((Decimal(str(v)) for v in values), Decimal(0)) / len(values))
    return {"n": len(values), "mean": mean, "min": min(values), "max": max(values)}


def attest_statistics(rows, expected, verify_measurements, snapshot_sha256):
    if not rows or len(rows) > 50:
        raise ValueError("aggregate_groups_empty_or_exceed_context_limit")
    if any(not isinstance(row, dict) or set(row) != AGGREGATE_FIELDS for row in rows):
        raise ValueError("aggregate_fields_invalid")
    properties = {row["property"] for row in rows if isinstance(row["property"], str)}
    if len(properties) != 1 or any(row["property"] not in properties for row in rows):
        raise ValueError("aggregate_requires_exactly_one_property")
    prop = next(iter(properties))
    groups = defaultdict(dict)
    for identity, member in expected.items():
        if member["property"] == prop:
            groups[(member["family"], member["unit"])][identity] = member
    seen = set()
    results = []
    for row in rows:
        if row["aggregate_schema"] != AGGREGATE_SCHEMA:
            raise ValueError("aggregate_schema_invalid")
        if any(
            value is not None and not isinstance(value, str)
            for value in (row["family"], row["unit"])
        ):
            raise ValueError("aggregate_group_invalid")
        group = (row["family"], row["unit"])
        if group not in groups or group in seen:
            raise ValueError("aggregate_group_missing_or_duplicated")
        seen.add(group)
        members = row["source_rows"]
        if not isinstance(members, list) or any(
            not isinstance(m, dict) or "aggregate_schema" in m for m in members
        ):
            raise ValueError("aggregate_members_invalid")
        verify_measurements(members)
        identities = [member["measurement_id"] for member in members]
        if len(set(identities)) != len(identities) or set(identities) != set(groups[group]):
            raise ValueError("aggregate_members_incomplete_or_duplicated")
        members = sorted(members, key=lambda member: member["measurement_id"])
        stats = descriptive([member["value"] for member in members])
        if type(row["n"]) is not int or row["n"] != stats["n"]:
            raise ValueError("aggregate_count_invalid")
        for key in ("mean", "min", "max"):
            value = _number(row[key])
            if not math.isclose(value, stats[key], rel_tol=1e-12, abs_tol=0.0):
                raise ValueError("aggregate_statistic_differs")
        membership = [
            {
                "measurement_id": m["measurement_id"],
                "paper_id": m["paper_id"],
                "row_sha256": digest(m),
            }
            for m in members
        ]
        conditions = [
            "current_density_mA_g",
            "c_rate",
            "voltage_low_V",
            "voltage_high_V",
            "cycle_number",
            "temperature_C",
        ]
        item = {
            "aggregate_schema": AGGREGATE_SCHEMA,
            "aggregate_snapshot_sha256": snapshot_sha256,
            "aggregate_members_sha256": digest(membership),
            "family": row["family"],
            "property": prop,
            "unit": row["unit"],
            **stats,
            "paper_count": len({m["paper_id"] for m in members}),
            "members": membership,
            "grounding_counts": dict(Counter(m["grounding_status"] or "unknown" for m in members)),
            "origin_counts": dict(Counter(m["data_origin"] or "unspecified" for m in members)),
            "condition_profiles": len(
                {digest({key: m[key] for key in conditions}) for m in members}
            ),
            "scope": "all_bound_measurements_of_one_property_grouped_by_family_and_unit",
            "counting_unit": "measurement_records_including_repeat_reports",
            "binding_level": "complete_bound_graph_snapshot",
            "complete_source_snapshot_bound": True,
            "claim_support": "not_assessed",
            "scientific_quality_certified": False,
        }
        item["aggregate_id"] = digest({k: v for k, v in item.items() if k != "members"})
        results.append(item)
    if seen != set(groups):
        raise ValueError("aggregate_groups_incomplete")
    return sorted(results, key=lambda item: (item["family"] or "", item["unit"] or ""))


def attest_fixed_query_statistics(rows):
    """Validate a result produced by the fixed read-only aggregate query.

    This can validate arithmetic and membership within the returned result, but it cannot
    independently prove graph-wide completeness. Controlled experiments additionally
    call ``BoundGraphRowAttestor`` against their bound graph snapshot.
    """
    if not isinstance(rows, list):
        raise ValueError("aggregate_rows_not_a_list")
    expected, groups, seen = {}, set(), set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != AGGREGATE_FIELDS:
            raise ValueError("aggregate_fields_invalid")
        group = (row["family"], row["property"], row["unit"])
        if group in groups:
            raise ValueError("aggregate_group_duplicated")
        groups.add(group)
        members = row["source_rows"]
        if not isinstance(members, list) or not members:
            raise ValueError("aggregate_members_invalid")
        for member in members:
            if not isinstance(member, dict) or "source_record_json" in member:
                raise ValueError("aggregate_member_fields_invalid")
            identity = member.get("measurement_id")
            if not isinstance(identity, str) or identity in seen:
                raise ValueError("aggregate_member_identity_invalid")
            seen.add(identity)
            if (member.get("family"), member.get("property"), member.get("unit")) != group:
                raise ValueError("aggregate_member_group_mismatch")
            if not isinstance(member.get("paper_id"), str) or not member["paper_id"]:
                raise ValueError("aggregate_member_source_missing")
            if not isinstance(member.get("evidence"), str) or not member["evidence"].strip():
                raise ValueError("aggregate_member_quote_missing")
            expected[identity] = member

    def verify_members(members):
        for member in members:
            if (
                member["measurement_id"] not in expected
                or member != expected[member["measurement_id"]]
            ):
                raise ValueError("aggregate_member_changed_during_verification")

    aggregates = attest_statistics(rows, expected, verify_members, snapshot_sha256=None)
    for item in aggregates:
        item["scope"] = "all_measurement_records_returned_by_fixed_family_statistics_query"
        item["binding_level"] = "self_consistent_fixed_query_result"
        item["complete_source_snapshot_bound"] = False
        item["aggregate_id"] = digest(
            {k: v for k, v in item.items() if k not in {"members", "aggregate_id"}}
        )
    return aggregates


def statistics_document(item, index, method):
    summary = {k: v for k, v in item.items() if k != "members"}
    text = (
        f"Graph-derived descriptive statistics: family={item['family']!r}; property={item['property']}; "
        f"unit={item['unit']!r}; n={item['n']}; mean={item['mean']}; min={item['min']}; max={item['max']}; "
        f"contributing papers={item['paper_count']}; condition profiles={item['condition_profiles']}. "
        f"Source binding: {item['binding_level']}. "
        "Scope: all matching measurement records returned by the fixed graph query, grouped by family and unit; "
        "repeat reports are retained. Conditions are pooled, not experimentally controlled. "
        "Source claims remain unreviewed. This is a computed dataset statistic, not a quotation "
        "or a unique-material count, population inference or controlled performance comparison."
    )
    return Document(
        page_content=text,
        metadata={
            "source_name": f"图谱派生统计 {item['family'] or 'unknown'} / {item['property']} / {item['unit'] or 'unknown'}",
            "modality": "graph_aggregate",
            "retrieval_channel": "graph_query",
            "aggregate_id": item["aggregate_id"],
            "aggregate_schema": AGGREGATE_SCHEMA,
            "aggregate_snapshot_sha256": item["aggregate_snapshot_sha256"],
            "aggregate_members_sha256": item["aggregate_members_sha256"],
            "aggregate_binding_level": item["binding_level"],
            "aggregate_complete_source_snapshot_bound": item["complete_source_snapshot_bound"],
            "aggregate_n": item["n"],
            "aggregate_paper_count": item["paper_count"],
            "aggregate_summary": summary,
            "graph_query_method": method,
            "graph_row_index": index,
            "claim_support": "not_assessed",
            "training_eligible": False,
        },
    )


def is_statistics_document(document):
    metadata = document.metadata
    summary = metadata.get("aggregate_summary")
    if metadata.get("modality") != "graph_aggregate" or not isinstance(summary, dict):
        return False
    identity = summary.get("aggregate_id")
    try:
        return (
            summary.get("aggregate_schema") == AGGREGATE_SCHEMA
            and metadata.get("aggregate_schema") == AGGREGATE_SCHEMA
            and summary.get("claim_support") == metadata.get("claim_support") == "not_assessed"
            and summary.get("scientific_quality_certified") is False
            and metadata.get("training_eligible") is False
            and not any(
                metadata.get(key) for key in ("paper_id", "publication_id", "doi", "evidence_quote")
            )
            and isinstance(identity, str)
            and len(identity) == 64
            and identity == metadata.get("aggregate_id")
            and identity == digest({k: v for k, v in summary.items() if k != "aggregate_id"})
            and all(
                summary.get(key.removeprefix("aggregate_")) == metadata.get(key)
                for key in ("aggregate_n", "aggregate_paper_count")
            )
            and all(
                summary.get(key) == metadata.get(key)
                for key in ("aggregate_snapshot_sha256", "aggregate_members_sha256")
            )
            and summary.get("binding_level") == metadata.get("aggregate_binding_level")
            and summary.get("complete_source_snapshot_bound")
            is metadata.get("aggregate_complete_source_snapshot_bound")
        )
    except (TypeError, ValueError):
        return False


def select_evidence_documents(documents, *, limit):
    """Keep every already-verified statistic group; fill the usual budget with other evidence."""
    aggregates, other = [], []
    for document in documents:
        (aggregates if is_statistics_document(document) else other).append(document)
    return [*aggregates, *other[: max(0, limit - len(aggregates))]]
