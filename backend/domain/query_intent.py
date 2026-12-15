"""Query-intent heuristics shared by the planner and retrieval (plan v2, R4)."""

from __future__ import annotations

import re

# 带条件的定量/筛选/排序问题：需要数值阈值或排序，并出现性能指标或单位
QUANT_CONDITION = re.compile(
    r"超过|高于|低于|不低于|不超过|大于|小于|最高|最低|排名|前\s*\d+|top\s*\d+"
    r"|more than|less than|higher than|lower than|at least|above|below|exceed|highest|lowest|"
    r"[<>≥≤]\s*\d",
    re.IGNORECASE,
)
QUANT_MEASURE = re.compile(
    r"mAh|容量|capacity|retention|保持率|电压|voltage|库仑|coulombic|能量密度|energy density"
    r"|扩散系数|diffusion coefficient|\d+\s*(?:C\b|cycles?|圈)",
    re.IGNORECASE,
)
GRAPH_STATISTICS = re.compile(
    r"统计|均值|平均值|记录数|多少|数量|\b(?:statistics|count|mean|minimum|maximum|average)\b",
    re.IGNORECASE,
)


def requests_graph_statistics(query: str) -> bool:
    # Average voltage is a measured property, not necessarily an aggregation request.
    text = re.sub(r"average\s+voltage|平均电压", "voltage", query, flags=re.IGNORECASE)
    return bool(GRAPH_STATISTICS.search(text))


def is_quantitative_query(query: str) -> bool:
    return bool((QUANT_CONDITION.search(query) or requests_graph_statistics(query)) and QUANT_MEASURE.search(query))
