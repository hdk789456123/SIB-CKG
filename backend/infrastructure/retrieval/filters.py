from __future__ import annotations

import re
from typing import Any

from langchain_core.documents import Document

_OP_MAP = {">=": "gte", ">": "gt", "<=": "lte", "<": "lt", "=": "gte", "==": "gte"}

_FIELD_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"容量|capacity|mah", re.IGNORECASE), "max_capacity_mAh_g"),
    (re.compile(r"保持率|retention", re.IGNORECASE), "best_retention_pct"),
    (re.compile(r"循环|cycle", re.IGNORECASE), "max_cycle_count"),
    (re.compile(r"倍率|c.?rate", re.IGNORECASE), "max_c_rate"),
    (re.compile(r"温度|temperature", re.IGNORECASE), "temperature_c"),
]

_CONDITION_RE = re.compile(
    r"(容量|capacity|mah|保持率|retention|循环|cycle|倍率|c[- ]?rate|温度|temperature)"
    r"\s*(>=|<=|>|<|==|=)\s*"
    r"([\d]+(?:\.\d+)?)",
    re.IGNORECASE,
)


def parse_filter_conditions(query: str) -> list[dict[str, Any]]:
    conditions: list[dict[str, Any]] = []
    for match in _CONDITION_RE.finditer(query):
        keyword, op_str, num_str = match.group(1), match.group(2), match.group(3)
        field = None
        for pattern, metadata_key in _FIELD_MAP:
            if pattern.search(keyword):
                field = metadata_key
                break
        if field is None:
            continue
        conditions.append(
            {
                "field": field,
                "op": _OP_MAP.get(op_str, "gt"),
                "value": float(num_str),
            }
        )
    return conditions


def _check_condition(value: Any, op: str, threshold: float) -> bool:
    if value is None:
        return True
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return True

    if op == "gt":
        return numeric > threshold
    if op == "gte":
        return numeric >= threshold
    if op == "lt":
        return numeric < threshold
    if op == "lte":
        return numeric <= threshold
    return True


def apply_metadata_filter(
    documents: list[Document],
    conditions: list[dict[str, Any]],
) -> list[Document]:
    if not conditions:
        return documents

    filtered = [
        doc
        for doc in documents
        if all(
            _check_condition(doc.metadata.get(condition["field"]), condition["op"], condition["value"])
            for condition in conditions
        )
    ]

    return filtered if filtered else documents
