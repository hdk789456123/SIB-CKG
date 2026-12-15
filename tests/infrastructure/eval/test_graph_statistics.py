from __future__ import annotations

import asyncio
import copy
import json
from collections import defaultdict
from types import SimpleNamespace

import pytest

from backend.domain.chat import TaskType
from backend.infrastructure.eval.controlled_workflow import (
    EvaluationAnswerService,
    explicit_citations,
)
from backend.infrastructure.eval.graph_query_binding import (
    BoundGraphQueryTool,
    BoundGraphRowAttestor,
    GraphQueryBindingError,
)
from backend.infrastructure.graph.kg_store import write_graph_files
from backend.infrastructure.graph.source_measurements import SourceMeasurementGraphBuilder
from backend.infrastructure.research.answering import AnswerService
from backend.infrastructure.research.planning import PlannerService
from backend.infrastructure.research.verification import _format_documents
from backend.infrastructure.retrieval.citations import (
    build_graph_citations,
    traceable_graph_documents,
)
from backend.infrastructure.tools.cypher_guard import guard_cypher
from backend.infrastructure.tools.graph_statistics import (
    AGGREGATE_SCHEMA,
    descriptive,
    digest,
    is_statistics_document,
    statistics_document,
)
from backend.infrastructure.tools.graph_tool import (
    GraphQueryTool,
    UnsupportedTemplateQuery,
    template_fallback,
)
from backend.infrastructure.tools.query_templates import (
    AGGREGATE_MEMBER_MAP,
    FAMILY_STATISTICS_QUERY,
    MEASUREMENT_SOURCE_MAP,
)
from backend.infrastructure.tools.text2cypher import Text2Cypher
from backend.workflows.research.contracts import RetrievedContext
from backend.workflows.research.nodes.graph_query import GraphQueryResult, make_graph_query_node


def aggregated_rows(attestor, prop="specific_capacity"):
    groups = defaultdict(list)
    for row in attestor.expected.values():
        if row["property"] == prop:
            groups[(row["family"], row["unit"])].append(
                {
                    key: copy.deepcopy(value)
                    for key, value in row.items()
                    if key != "source_record_json"
                }
            )
    return [
        {
            "aggregate_schema": AGGREGATE_SCHEMA,
            "family": family,
            "property": prop,
            "unit": unit,
            **descriptive([r["value"] for r in rows]),
            "source_rows": rows,
        }
        for (family, unit), rows in groups.items()
    ]


@pytest.fixture
def stats_graph(tmp_path):
    builder = SourceMeasurementGraphBuilder(graph_version="synthetic-statistics")
    for i, (paper, formula, value, unit) in enumerate(
        [
            ("P101", "Na2/3MnO2", 100.0, "mAh/g"),
            ("P101", "Na2/3MnO2", 200.0, "mAh/g"),
            ("P102", "Na3V2(PO4)3", 120.0, "mAh/g"),
        ]
    ):
        builder.add_source_measurement(
            {
                "paper_id": paper,
                "material_mention": f"sample-{i}",
                "formula": formula,
                "property": "specific_capacity",
                "value": value,
                "unit": unit,
                "c_rate": float(i + 1),
                "cycle_number": 100 * (i + 1),
                "grounding_status": "pass",
                "grounding_similarity": 1.0,
                "evidence_quote": f"Synthetic sample-{i} delivered {value} {unit}.",
                "chunk_id": f"c{i}",
            },
            source_input_sha256="a" * 64,
            source_line_number=i + 1,
        )
    files = write_graph_files(builder.graph, tmp_path / "graph")
    return BoundGraphRowAttestor(files["nodes"], files["edges"])


def test_complete_group_membership_statistics_and_stable_identity(stats_graph):
    rows = aggregated_rows(stats_graph)
    verified = stats_graph.verify(rows)
    assert verified["all_aggregate_members_complete"] and verified["unique_measurements"] == 3
    assert len(verified["aggregates"]) == 2
    group = next(r for r in verified["aggregates"] if r["n"] == 2)
    assert group["mean"] == 150 and group["paper_count"] == 1 and group["condition_profiles"] == 2
    assert group["claim_support"] == "not_assessed" and not group["scientific_quality_certified"]
    reversed_rows = copy.deepcopy(rows[::-1])
    for row in reversed_rows:
        row["source_rows"].reverse()
    assert stats_graph.verify(reversed_rows)["aggregates"] == verified["aggregates"]
    assert all("row_sha256" in m for r in verified["aggregates"] for m in r["members"])


@pytest.mark.parametrize(
    "mutation",
    [
        "omit_group",
        "duplicate_group",
        "omit_member",
        "duplicate_member",
        "foreign_member",
        "bad_value",
        "bad_quote",
        "bad_condition",
        "forged_state",
        "n_bool",
        "mean_bool",
        "n_wrong",
        "mean_wrong",
        "max_wrong",
        "nan",
        "extra_field",
        "missing_field",
        "nested",
        "wrong_schema",
    ],
)
def test_aggregate_tampering_is_rejected(stats_graph, mutation):
    rows = aggregated_rows(stats_graph)
    group = next(row for row in rows if row["n"] == 2)
    if mutation == "omit_group":
        rows.pop()
    elif mutation == "duplicate_group":
        rows.append(copy.deepcopy(group))
    elif mutation == "omit_member":
        group["source_rows"].pop()
    elif mutation == "duplicate_member":
        group["source_rows"].append(copy.deepcopy(group["source_rows"][0]))
    elif mutation == "foreign_member":
        group["source_rows"][0]["measurement_id"] = "foreign"
    elif mutation == "bad_value":
        group["source_rows"][0]["value"] = 999
    elif mutation == "bad_quote":
        group["source_rows"][0]["evidence"] = "invented"
    elif mutation == "bad_condition":
        group["source_rows"][0]["c_rate"] = 99
    elif mutation == "forged_state":
        group["source_rows"][0]["claim_support"] = "approved"
    elif mutation == "n_bool":
        group["n"] = True
    elif mutation == "mean_bool":
        group["mean"] = True
    elif mutation == "n_wrong":
        group["n"] = 999
    elif mutation == "mean_wrong":
        group["mean"] = 999
    elif mutation == "max_wrong":
        group["max"] = 999
    elif mutation == "nan":
        group["mean"] = float("nan")
    elif mutation == "extra_field":
        group["paper_id"] = "P101"
    elif mutation == "missing_field":
        del group["source_rows"]
    elif mutation == "nested":
        group["source_rows"] = [copy.deepcopy(rows[0])]
    elif mutation == "wrong_schema":
        group["aggregate_schema"] = "fake"
    with pytest.raises(GraphQueryBindingError):
        stats_graph.verify(rows)


def test_mixed_units_are_separate_and_cross_unit_pooling_is_rejected(stats_graph):
    # Explicit synthetic variation, not an accepted scientific unit conversion.
    member = copy.deepcopy(next(iter(stats_graph.expected.values())))
    member.update(measurement_id="synthetic-other-unit", unit="Ah/g", value=0.1)
    stats_graph.expected[member["measurement_id"]] = member
    rows = aggregated_rows(stats_graph)
    assert {r["unit"] for r in stats_graph.verify(rows)["aggregates"]} == {"mAh/g", "Ah/g"}
    first = next(r for r in rows if r["unit"] == "mAh/g" and r["family"] == member["family"])
    first["source_rows"].append(member)
    with pytest.raises(GraphQueryBindingError):
        stats_graph.verify(rows)


def test_bound_tool_node_citations_and_prompts_keep_aggregate_separate_from_papers(
    stats_graph, monkeypatch
):
    rows = aggregated_rows(stats_graph)
    result = GraphQueryResult("ok", rows, method="synthetic")
    delegate = SimpleNamespace(_text2cypher=object(), query=lambda _: result)
    tool = BoundGraphQueryTool(delegate, stats_graph)
    state = {
        "query": "各家族比容量统计",
        "plan_draft": SimpleNamespace(task_type=TaskType.QUANTITATIVE),
        "retrieved_context": RetrievedContext(),
    }
    context = make_graph_query_node(tool)(state)["retrieved_context"]
    assert len(context.documents) == len(context.citations) == 2
    assert tool.calls[0]["all_aggregate_members_complete"]
    for doc, citation in zip(context.documents, context.citations, strict=True):
        assert is_statistics_document(doc) and doc.metadata["aggregate_summary"]["n"] >= 1
        assert (
            "source_rows" not in str(doc.metadata)
            and "members" not in doc.metadata["aggregate_summary"]
        )
        assert not citation.paper_id and not citation.doi and not citation.evidence_quote
        assert citation.aggregate_id == doc.metadata["aggregate_id"]
        assert citation.claim_support == "not_assessed" and citation.training_eligible is False
    block = AnswerService(None)._evidence_block(context.documents)
    judge = _format_documents(context.documents)
    assert "Computed graph aggregate metadata" in block and "aggregate_summary" in judge
    assert "repeat reports" in block and "not experimentally controlled" in block
    monkeypatch.setattr(AnswerService, "answer", lambda self, **kwargs: "fixture")
    service = EvaluationAnswerService(None)
    assert service.answer(retrieved=context) == "fixture"
    assert service.allowed_papers == set() and len(service.allowed_aggregates) == 2
    marker = next(iter(service.allowed_aggregates))
    assert explicit_citations(f"[[graph:{marker}]]", service.allowed_papers) == []


def test_unattested_aggregate_does_not_enter_workflow_context(stats_graph):
    result = GraphQueryResult("ok", aggregated_rows(stats_graph))
    tool = SimpleNamespace(query=lambda _: result)
    update = make_graph_query_node(tool)(
        {
            "query": "q",
            "plan_draft": SimpleNamespace(task_type=TaskType.QUANTITATIVE),
            "retrieved_context": RetrievedContext(),
        }
    )
    assert "retrieved_context" not in update


def test_aggregate_metadata_mutation_is_not_traceable(stats_graph):
    item = stats_graph.verify(aggregated_rows(stats_graph))["aggregates"][0]
    doc = statistics_document(item, 0, "fixture")
    doc.metadata["aggregate_summary"]["n"] = 999
    assert not is_statistics_document(doc)
    assert traceable_graph_documents([doc]) == [] and build_graph_citations([doc]) == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("claim_support", "human_approved"),
        ("training_eligible", True),
        ("aggregate_complete_source_snapshot_bound", False),
        ("paper_id", "P999"),
        ("doi", "10.fake/aggregate"),
        ("evidence_quote", "invented aggregate quote"),
    ],
)
def test_aggregate_cannot_change_its_review_state_or_become_a_paper(stats_graph, field, value):
    item = stats_graph.verify(aggregated_rows(stats_graph))["aggregates"][0]
    doc = statistics_document(item, 0, "fixture")
    doc.metadata[field] = value
    assert not is_statistics_document(doc)
    assert traceable_graph_documents([doc]) == []
    doc.metadata.update(paper_id="P999", evidence_quote="invented aggregate quote")
    assert build_graph_citations([doc]) == []


def test_all_aggregate_groups_reach_answer_judge_and_controlled_marker_bindings(
    stats_graph, monkeypatch
):
    item = stats_graph.verify(aggregated_rows(stats_graph))["aggregates"][0]
    documents = []
    for index in range(10):
        synthetic = copy.deepcopy(item)
        synthetic["family"] = f"synthetic-family-{index}"
        synthetic["aggregate_id"] = digest(
            {k: v for k, v in synthetic.items() if k not in {"members", "aggregate_id"}}
        )
        documents.append(statistics_document(synthetic, index, "synthetic_context_limit"))
    answer_text = AnswerService(None)._evidence_block(documents)
    judge_text = _format_documents(documents)
    for document in documents:
        assert document.metadata["aggregate_id"] in answer_text
        assert document.metadata["aggregate_id"] in judge_text
    monkeypatch.setattr(AnswerService, "answer", lambda self, **kwargs: "fixture")
    answerer = EvaluationAnswerService(None)
    answerer.answer(retrieved=RetrievedContext(documents=documents))
    assert len(answerer.allowed_aggregates) == 10 and not answerer.allowed_papers


@pytest.mark.parametrize(
    "question",
    [
        "各家族比容量记录数、均值、最小值和最大值统计",
        "Mean and count of specific capacity by family",
        "family statistics of capacity retention",
        "各体系平均电压记录数统计",
    ],
)
def test_statistics_intent_is_quantitative_and_uses_complete_source_template(question):
    assert PlannerService.__new__(PlannerService)._classify_task(question) is TaskType.QUANTITATIVE
    name, params = template_fallback(question)
    assert name == "family_statistics" and set(params) == {"property"}
    assert guard_cypher(FAMILY_STATISTICS_QUERY).limit == 50


@pytest.mark.parametrize(
    "question",
    [
        "Mean capacity",
        "各家族容量在1C的均值",
        "各家族比容量超过100的记录数",
        "各家族层状氧化物比容量统计",
        "各家族比容量唯一材料数量",
        "各家族比容量论文数统计",
        "各家族比容量温度统计",
        "各家族比容量和平均电压统计",
        "Mean capacity by family in air",
        "Mean NVP capacity by family",
        "Weighted mean capacity by family",
        "各家族比容量中位数统计",
        "各家族比容量材料数量",
    ],
)
def test_unsupported_statistics_are_not_broadened_to_top_materials(question):
    with pytest.raises(UnsupportedTemplateQuery):
        template_fallback(question)


def test_measurement_map_carries_all_row_fields():
    import re

    assert set(re.findall(r"(?:\{|,\s*)(\w+):", MEASUREMENT_SOURCE_MAP)) == set(
        BoundGraphRowAttestor._FIELDS
    )
    assert "source_record_json" not in AGGREGATE_MEMBER_MAP
    assert set(re.findall(r"(?:\{|,\s*)(\w+):", AGGREGATE_MEMBER_MAP)) == (
        set(BoundGraphRowAttestor._FIELDS) - {"source_record_json"}
    )


def test_text2cypher_repairs_incomplete_aggregate_to_complete_witnesses(stats_graph):
    rows = aggregated_rows(stats_graph)
    answers = iter([rows[:1], rows])
    prompts = []

    class Backend:
        async def complete(self, messages):
            prompts.append(messages)
            return json.dumps(
                {"cypher": FAMILY_STATISTICS_QUERY.replace("$property", "'specific_capacity'")}
            ), {}

    reader = SimpleNamespace(read=lambda *a, **k: next(answers))
    result = asyncio.run(
        Text2Cypher(Backend(), reader, row_validator=stats_graph.verify).run("各家族比容量统计")
    )
    assert result.status == "ok" and result.attempts == 2
    assert "aggregate_groups_incomplete" in prompts[-1][-1]["content"]


def test_statistics_use_complete_fixed_query_without_model_generation(stats_graph):
    class Text:
        async def run(self, _):
            pytest.fail("fixed aggregate query must not call the model")

    queries = []

    def read(query, params):
        queries.append((query, params))
        return aggregated_rows(stats_graph)

    result = BoundGraphQueryTool(
        GraphQueryTool(Text(), SimpleNamespace(read=read)), stats_graph
    ).query("各家族比容量统计")
    assert result.method == "template:family_statistics" and result.aggregate_attestations
    assert len(queries) == 1 and queries[0][1] == {"property": "specific_capacity"}


def test_statistics_query_is_bound_to_requested_property_and_unsupported_queries_skip_model(
    stats_graph,
):
    requested = aggregated_rows(stats_graph, prop="capacity_retention")
    calls = []

    class Text:
        async def run(self, question):
            calls.append(question)
            return SimpleNamespace(
                status="ok", rows=aggregated_rows(stats_graph), cypher="wrong property"
            )

    queries = []

    def read(query, params):
        queries.append((query, params))
        return requested

    result = GraphQueryTool(Text(), SimpleNamespace(read=read)).query("各家族保持率统计")
    assert result.method == "template:family_statistics"
    assert calls == [] and queries[0][1] == {"property": "capacity_retention"}

    calls.clear()
    unsupported = GraphQueryTool(Text(), SimpleNamespace(read=read)).query("各家族比容量在1C下统计")
    assert unsupported.status == "unsupported"
    assert calls == []


def test_ordinary_statistics_are_self_consistent_only_and_controlled_rechecks_complete_graph(
    stats_graph,
):
    rows = aggregated_rows(stats_graph)
    ordinary = GraphQueryTool(None, SimpleNamespace(read=lambda *a: rows)).query("各家族比容量统计")
    assert ordinary.status == "ok"
    item = ordinary.aggregate_attestations[0]
    assert item["aggregate_snapshot_sha256"] is None
    assert not item["complete_source_snapshot_bound"]
    doc = statistics_document(item, 0, ordinary.method)
    citation = build_graph_citations([doc])[0]
    assert citation["aggregate_complete_source_snapshot_bound"] is False
    assert citation["aggregate_binding_level"] == "self_consistent_fixed_query_result"
    controlled = BoundGraphQueryTool(
        SimpleNamespace(_text2cypher=None, query=lambda _: ordinary), stats_graph
    ).query("q")
    assert all(item["complete_source_snapshot_bound"] for item in controlled.aggregate_attestations)


def test_self_consistent_partial_database_response_is_rejected_by_controlled_tool(stats_graph):
    rows = aggregated_rows(stats_graph)
    group = next(row for row in rows if row["n"] == 2)
    group["source_rows"].pop()
    group.update(descriptive([member["value"] for member in group["source_rows"]]))
    ordinary = GraphQueryTool(None, SimpleNamespace(read=lambda *a: rows))
    assert ordinary.query("各家族比容量统计").status == "ok"
    with pytest.raises(GraphQueryBindingError):
        BoundGraphQueryTool(ordinary, stats_graph).query("各家族比容量统计")
