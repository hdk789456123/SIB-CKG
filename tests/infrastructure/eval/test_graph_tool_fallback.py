from __future__ import annotations

import re

import pytest

from backend.infrastructure.tools.cypher_guard import CypherRejected, guard_cypher
from backend.infrastructure.tools.graph_tool import GraphQueryTool, template_fallback
from backend.infrastructure.tools.query_templates import TEMPLATES, render_parameters


class RecordingReader:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def read(self, cypher: str, parameters=None, *, timeout_s: float = 10.0):
        self.calls.append((cypher, parameters))
        return [{"value": 160, "paper_id": "P101", "evidence": ["160 mAh/g"]}]


def test_fallback_preserves_rate_window_cycles_and_structure() -> None:
    name, parameters = template_fallback(
        "Which O3 cathodes exceed 150 mAh/g at 1C between 2 and 4.3 V after 100 cycles?"
    )
    assert name == "filter_by_value_and_condition"
    assert parameters["property"] == "specific_capacity"
    assert parameters["min_value"] == 150
    assert parameters["min_value_inclusive"] is False
    assert parameters["c_rate"] == 1
    assert parameters["voltage_low_V"] == 2
    assert parameters["voltage_high_V"] == 4.3
    assert parameters["cycle_number"] == 100
    assert parameters["structure_type"] == "O3"
    cypher = TEMPLATES[name].cypher
    for parameter in ("c_rate", "voltage_low_V", "voltage_high_V", "cycle_number", "structure_type"):
        assert f"${parameter}" in cypher


def test_chinese_fallback_keeps_p2_and_exact_conditions() -> None:
    reader = RecordingReader()
    result = GraphQueryTool(None, reader).query("筛选1C下、2–4.3 V、100次循环后容量不低于150 mAh/g的P2材料")
    assert result.status == "ok"
    _cypher, parameters = reader.calls[0]
    assert parameters["structure_type"] == "P2"
    assert parameters["c_rate"] == 1
    assert parameters["voltage_low_V"] == 2
    assert parameters["voltage_high_V"] == 4.3
    assert parameters["cycle_number"] == 100
    assert parameters["min_value_inclusive"] is True


def test_condition_only_ranking_does_not_lose_filters() -> None:
    name, parameters = template_fallback("Rank the highest O3 capacities at 1C after 100 cycles")
    assert name == "top_materials"
    assert parameters["c_rate"] == 1
    assert parameters["cycle_number"] == 100
    assert parameters["structure_type"] == "O3"
    assert "$c_rate" in TEMPLATES[name].cypher
    assert "$cycle_number" in TEMPLATES[name].cypher
    assert "$structure_type" in TEMPLATES[name].cypher


@pytest.mark.parametrize("question", [
    "Which O3 cathodes exceed 150 mAh/g at 25 °C?",
    "Which cathodes exceed 150 mAh/g between 0.1C and 1C?",
    "Which cathodes exceed 150 mAh/g above 4.3 V?",
    "Which cathodes exceed 150 mAh/g after 100 cycles at high temperature?",
    "Which Ti-doped cathodes exceed 150 mAh/g at 1C?",
    "What capacity does Na3V2(PO4)3 deliver at 1C?",
    "Which cathodes exceed 150 mAh/g at high voltage?",
    "Which P3 cathodes exceed 150 mAh/g at 1C?",
    "Which cathodes except O3 exceed 150 mAh/g at 1C?",
])
def test_unsupported_conditions_never_execute_broadened_template(question: str) -> None:
    reader = RecordingReader()
    result = GraphQueryTool(None, reader).query(question)
    assert result.status == "unsupported"
    assert result.rows == []
    assert reader.calls == []


def test_explicit_top_limit_is_kept_with_a_property_threshold() -> None:
    name, parameters = template_fallback("Which top 3 O3 cathodes exceed 150 mAh/g at 1C?")
    assert parameters["limit"] == 3
    assert "LIMIT $limit" in TEMPLATES[name].cypher


def test_cycle_minimum_is_distinct_from_exact_cycle_count() -> None:
    _name, parameters = template_fallback("Rank O3 capacity after at least 100 cycles at 1C")
    assert parameters["min_cycles"] == 100
    assert parameters["cycle_number"] is None


def test_all_templates_pass_guard_and_declare_every_parameter() -> None:
    for name, template in TEMPLATES.items():
        guarded = guard_cypher(template.cypher, trusted_parameters=True)
        assert guarded.limit <= 200
        assert set(re.findall(r"\$(\w+)", template.cypher)) == set(template.parameters), name
        assert set(render_parameters(name)) == set(template.parameters)
    assert render_parameters("top_materials", limit=10000)["limit"] == 200
    with pytest.raises(KeyError, match="unknown parameters"):
        render_parameters("top_materials", injected_clause="DELETE")


@pytest.mark.parametrize("query", [
    "MATCH (m:Material) DELETE m RETURN m",
    "MATCH (m:Material) SET m.label = 'x' RETURN m",
    "MATCH (m:Material) RETURN m; CREATE (n:Material)",
    "CALL apoc.create.node([], {}) RETURN 1",
    "MATCH (m:Material) // ignore guard\nRETURN m",
    "LOAD CSV FROM 'https://example.test/data.csv' AS row RETURN row",
])
def test_query_guard_rejects_writes_and_injection(query: str) -> None:
    with pytest.raises(CypherRejected):
        guard_cypher(query)
