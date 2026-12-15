from __future__ import annotations

import asyncio
import hashlib
import json
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, AIMessageChunk

from backend.domain.chat import TaskType
from backend.infrastructure.ai.chat_models import ChatRole
from backend.infrastructure.diagnostics import capture_degradations, report_degradation
from backend.infrastructure.eval import controlled_workflow as controlled
from backend.infrastructure.eval.controlled_resources import (
    ControlledProtocol,
    ReadyResources,
    ResourceNotReady,
    compile_controlled,
    expected_graph,
    preflight,
    verify_database,
)
from backend.infrastructure.eval.qa_eval import BenchmarkItem
from backend.infrastructure.eval.qa_runner import run_benchmark
from backend.infrastructure.research.planning import PlannerService, PlanSchema
from backend.infrastructure.retrieval.rerank import rerank_documents
from backend.infrastructure.tools.graph_tool import run_sync
from backend.infrastructure.verification.runtime import VerificationRuntimeSettings
from backend.workflows.research.contracts import GraphRAGContext, RetrievedContext
from backend.workflows.research.policies.evidence import EvidencePolicySettings


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bound(path):
    return {"path": str(path), "sha256": sha(path)}


@pytest.fixture
def inputs(tmp_path):
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    corpus, graph, model, index = [
        tmp_path / name for name in ("corpus", "graph", "model", "index")
    ]
    for path in (corpus, graph, model, index):
        path.mkdir()
    for name in ("manifest.json", "chunk_preview.jsonl"):
        (corpus / name).write_text("{}\n")
    for name in ("nodes.jsonl", "edges.jsonl"):
        (graph / name).write_text("{}\n")
    (index / "manifest.json").write_text("{}\n")
    (model / "marker").write_text("synthetic model marker, never loaded")
    encoding = tmp_path / "encoding"
    encoding.mkdir()
    (encoding / "contract.json").write_text("{}\n")

    def role(model, family):
        return {
            "model": model,
            "family": family,
            "api_key_env": "TEST_KEY",
            "base_url_env": "TEST_URL",
        }

    data = {
        "schema_version": "controlled_workflow_protocol_v1",
        "primary": role("qwen-fixture", "qwen"),
        "fast": role("qwen-fast-fixture", "qwen"),
        "judge": role("deepseek-fixture", "deepseek"),
        "corpus_manifest": bound(corpus / "manifest.json"),
        "graph_nodes": bound(graph / "nodes.jsonl"),
        "graph_edges": bound(graph / "edges.jsonl"),
        "aliases": bound(root / "data/kg/aliases.csv"),
        "encoding_contract": bound(encoding / "contract.json"),
        "processed_dir": str(corpus),
        "chroma_dir": str(index / "chroma"),
        "collection_name": "fixture",
        "bound_index_dir": str(index),
        "embedding_model_dir": str(model),
        "reranker_model_dir": str(model),
        "graph_entity_model_dir": str(model),
        "reranker_files_sha256": {"marker": sha(model / "marker")},
        "graph_entity_files_sha256": {"marker": sha(model / "marker")},
    }
    protocol = ControlledProtocol.model_validate(data)
    credentials = {
        "TEST_KEY": "synthetic-credential-never-serialize",
        "TEST_URL": "https://fixture.invalid/v1",
    }
    return protocol, credentials


class Fast:
    def __init__(self):
        self.calls = 0
        self.fail = False
        self.usage = None

    def with_structured_output(self, schema, *, include_raw=False):
        if include_raw:

            def invoke(messages):
                return {
                    "parsed": self.plan(messages),
                    "raw": AIMessage(content="{}", usage_metadata=self.usage),
                    "parsing_error": None,
                }

            return SimpleNamespace(invoke=invoke)
        return SimpleNamespace(invoke=self.plan)

    def plan(self, messages):
        self.calls += 1
        if self.fail:
            raise RuntimeError("synthetic-secret-from-error-must-not-serialize")
        return PlanSchema(
            task_type=TaskType.FACT_QA,
            sub_tasks=["retrieve"],
            retrieval_focus=["text"],
            expected_output_format="answer",
            entities=[],
        )

    def invoke(self, prompt):
        self.calls += 1
        return AIMessage(content=f"reformulated query {self.calls}", usage_metadata=self.usage)


class Registry:
    def __init__(self):
        self.fast = Fast()
        self.primary_calls = 0
        self.judge_calls = 0
        self.answer = "Grounded explanation [[paper:P1]]."
        self.messages = []

    def is_configured(self, role):
        return True

    def get(self, role):
        if role is ChatRole.FAST:
            return self.fast
        return SimpleNamespace(invoke=lambda messages: self.invoke(role, messages))

    def invoke(self, role, messages):
        self.messages.append(messages)
        if role is ChatRole.PRIMARY:
            self.primary_calls += 1
            return AIMessage(content=self.answer)
        self.judge_calls += 1
        return AIMessage(
            content=json.dumps(
                {
                    "claims": [
                        {
                            "claim": "Grounded explanation",
                            "verdict": "supported",
                            "evidence_ids": [1],
                        }
                    ],
                    "overall_confidence": 0.99,
                }
            )
        )


class Retriever:
    def __init__(self, *, empty=False, scores=True):
        self.empty, self.scores = empty, scores

    def retrieve(self, **kwargs):
        docs = (
            []
            if self.empty
            else [
                Document(
                    page_content="A grounded sodium cathode explanation.",
                    metadata={
                        "chunk_id": "c1",
                        "paper_id": "P1",
                        "source_name": "Paper one",
                        "page": 1,
                        "source_completeness": "synthetic_fixture",
                        "reranker_score": 1.0,
                    }
                    if self.scores
                    else {
                        "chunk_id": "c1",
                        "paper_id": "P1",
                        "source_name": "Paper one",
                        "page": 1,
                    },
                )
            ]
        )
        return RetrievedContext(documents=docs)


def system(inputs, *, recipe_name="s3", registry=None, retriever=None, database_verified=False):
    protocol, credentials = inputs
    recipe = compile_controlled(protocol, recipe_name, credentials)
    registry = registry or Registry()

    def container(recipe):
        return SimpleNamespace(
            chat_model_registry=registry,
            planner_service=PlannerService(registry),
            retrieval_service=retriever or Retriever(),
            verification_runtime=VerificationRuntimeSettings.from_app_settings(recipe.settings),
            evidence_policy_settings=EvidencePolicySettings.from_app_settings(recipe.settings),
        )

    ready = ReadyResources(
        None,
        None,
        {
            "operational_resources_verified": True,
            "fixture_only": True,
            **({"database": {"fixture_verification": True}} if database_verified else {}),
        },
    )
    return controlled.ControlledWorkflowSystem(
        protocol, recipe, ready, container_factory=container
    ), registry


@pytest.mark.parametrize("recipe_name", ["s3", "s4", "no_judge", "no_rerank", "hyde_on", "hyde_off"])
def test_controlled_recipes_force_zero_sdk_retries_and_publish_it(inputs, monkeypatch, recipe_name):
    monkeypatch.setenv("CHAT_SDK_MAX_RETRIES", "12")
    protocol, credentials = inputs
    recipe = compile_controlled(protocol, recipe_name, credentials)
    assert recipe.settings.chat_sdk_max_retries == 0
    assert recipe.public["settings"]["chat_sdk_max_retries"] == 0


@pytest.mark.parametrize("value", [None, 1, False])
def test_controlled_constructor_rejects_uncontrolled_retries_before_model_construction(inputs, value):
    from dataclasses import replace

    protocol, credentials = inputs
    recipe = compile_controlled(protocol, "s3", credentials)
    bad = replace(recipe, settings=recipe.settings.model_copy(update={"chat_sdk_max_retries": value}))
    ready = ReadyResources(None, None, {"operational_resources_verified": True})
    with pytest.raises(ResourceNotReady, match="controlled_sdk_retries_must_be_zero"):
        controlled.ControlledWorkflowSystem(
            protocol, bad, ready, container_factory=lambda _: pytest.fail("must reject first")
        )


def test_native_s3_execution_credits_only_explicit_publication_markers(inputs):
    adapter, registry = system(inputs)
    answer = adapter.answer("Explain the cathode.")
    assert answer.cited_papers == ["P1"] and answer.cost_tokens is None
    assert registry.primary_calls == 1 and registry.judge_calls >= 1
    trace = adapter.metadata["executions"][0]
    assert trace["status"] == "completed" and trace["degradations"] == []
    assert trace["available_papers"] == ["P1"] and trace["generations"][0]["actual_messages_sha256"]
    assert adapter.metadata["construction_mode"] == "test_fixture"
    assert "graph_query" not in adapter.metadata["topology"]["nodes"]
    assert adapter.recipe.settings.graph_retrieval_enabled


def test_nested_native_planner_answer_and_judge_usage_is_complete_and_per_question(inputs):
    registry = Registry()
    counts = {"input_tokens": 2, "output_tokens": 3, "total_tokens": 5}
    registry.fast.usage = counts
    original = registry.invoke

    def invoke(role, messages):
        return original(role, messages).model_copy(update={"usage_metadata": counts})

    registry.invoke = invoke
    adapter, _ = system(inputs, registry=registry)
    for _ in range(2):
        answer = adapter.answer("Explain the cathode.")
        trace = adapter.metadata["executions"][-1]
        summary = trace["usage_summary"]
        assert {"planner", "answer_generation", "independent_judge"} <= {
            c["component"] for c in trace["model_calls"]
        }
        assert summary["unknown_usage_n"] == 0
        assert answer.cost_tokens == 5 * summary["invocations"]
        assert summary["monetary_cost"] is None and summary["underlying_http_requests"] is None


def test_usage_write_failure_stops_later_workflow_model_calls_and_final_validation(inputs):
    adapter, registry = system(inputs)

    def broken(*args):
        raise OSError("disk unavailable")

    adapter.set_usage_sink(broken)
    for _ in range(2):
        with pytest.raises(controlled.SystemOperationalError):
            adapter.answer("Explain the cathode.")
    assert registry.fast.calls == registry.primary_calls == registry.judge_calls == 0
    with pytest.raises(controlled.SystemOperationalError):
        adapter.finish_validation()


def test_native_answer_node_stream_callback_is_accounted_without_forcing_invoke(inputs):
    registry = Registry()
    counts = {"input_tokens": 2, "output_tokens": 3, "total_tokens": 5}
    registry.fast.usage = counts
    original_get = registry.get
    streams = []

    def get(role):
        if role is ChatRole.PRIMARY:

            def stream(messages):
                streams.append(messages)
                yield AIMessageChunk(content=registry.answer)
                yield AIMessageChunk(content="", usage_metadata=counts)

            return SimpleNamespace(
                stream=stream,
                invoke=lambda messages: pytest.fail(
                    "stream-capable model must keep native streaming behavior"
                ),
            )
        return original_get(role)

    registry.get = get
    adapter, _ = system(inputs, registry=registry)
    answer = adapter.answer("Explain the cathode.")
    trace = adapter.metadata["executions"][0]
    assert len(streams) == 1 and answer.cited_papers == ["P1"]
    call = next(c for c in trace["model_calls"] if c["component"] == "answer_generation_stream")
    assert call["total_tokens"] == 5 and call["transport"] == "langchain_stream"


def test_unused_and_invented_citations_are_not_credited(inputs):
    adapter, registry = system(inputs)
    registry.answer = "No explicit publication marker."
    assert adapter.answer("Explain.").cited_papers == []
    registry.answer = "Claim [[paper:P99]] and [[paper:P1]]."
    assert adapter.answer("Explain.").cited_papers == ["P1", "unresolved:P99"]
    assert controlled.explicit_citations("cycle [1] or year [2026]", {"P1"}) == []


def test_citation_markers_bind_each_numbered_evidence_section_without_ambiguity(inputs):
    class MixedRetriever(Retriever):
        def retrieve(self, **kwargs):
            result = super().retrieve(**kwargs)
            result.documents.append(
                Document(
                    page_content="Another cathode evidence.",
                    metadata={"paper_id": "P2", "source_name": "Paper one", "reranker_score": 0.8},
                )
            )
            result.graph_rag = GraphRAGContext(
                evidence_documents=[
                    Document(
                        page_content="Graph evidence with the same local index one.",
                        metadata={
                            "paper_id": "P3",
                            "evidence_id": "e3",
                            "source_name": "Paper one",
                        },
                    )
                ]
            )
            return result

    adapter, registry = system(inputs, retriever=MixedRetriever())
    adapter.answer("Explain.")
    bindings = adapter.metadata["executions"][0]["generations"][0]["evidence_bindings"]
    assert [
        (b["evidence_section"], b["evidence_number"], b["publication_marker"]) for b in bindings
    ] == [
        ("retrieved_evidence", 1, "[[paper:P1]]"),
        ("retrieved_evidence", 2, "[[paper:P2]]"),
        ("traceable_graph_evidence", 1, "[[paper:P3]]"),
    ]
    assert json.dumps(bindings, ensure_ascii=False) in registry.messages[0][-1].content


def test_trace_persistence_failure_stops_following_model_calls(inputs):
    adapter, registry = system(inputs)
    positions = []

    def failed_sink(position, trace):
        positions.append(position)
        raise OSError("synthetic secret in storage exception")

    adapter.set_trace_sink(failed_sink)
    with pytest.raises(controlled.SystemOperationalError, match="trace_persistence_unavailable"):
        adapter.answer("Explain.")
    counts = registry.primary_calls, registry.judge_calls, registry.fast.calls
    with pytest.raises(controlled.SystemOperationalError):
        adapter.answer("Another question.")
    assert counts == (registry.primary_calls, registry.judge_calls, registry.fast.calls)
    assert positions == [1]
    assert all(t["status"] == "operational_error" for t in adapter.metadata["executions"])
    assert adapter.metadata["executions"][0]["failure_code"] == "trace_persistence_unavailable"
    with pytest.raises(controlled.SystemOperationalError):
        adapter.finish_validation()
    assert "synthetic secret" not in json.dumps(adapter.metadata)


def test_degraded_planner_is_an_explicit_failed_benchmark_item(inputs):
    adapter, registry = system(inputs)
    registry.fast.fail = True
    results = run_benchmark(
        [BenchmarkItem(id="x", category="mechanism", question="Explain.", rubric=["Grounded"])],
        adapter,
    )
    assert (
        len(results) == 1
        and not results[0].correct
        and results[0].error.startswith("SystemOperationalError:")
    )
    trace = adapter.metadata["executions"][0]
    assert trace["degradations"][0]["component"] == "planner"
    assert trace["raw_answer_not_yet_scored"]
    assert "synthetic-secret-from-error" not in json.dumps(adapter.metadata)


def test_missing_reranker_scores_cannot_be_reported_as_a_healthy_run(inputs):
    adapter, _ = system(inputs, retriever=Retriever(scores=False))
    with pytest.raises(controlled.SystemOperationalError):
        adapter.answer("Explain.")
    assert any(
        e["code"] == "required_scores_missing"
        for e in adapter.metadata["executions"][0]["degradations"]
    )


def test_true_no_evidence_refusal_is_not_treated_as_a_component_failure(inputs):
    adapter, registry = system(inputs, retriever=Retriever(empty=True))
    result = adapter.answer("Unknown cathode?")
    assert result.cited_papers == [] and registry.primary_calls == 0
    assert adapter.metadata["executions"][0]["status"] == "completed"
    assert adapter.metadata["executions"][0]["degradations"] == []


def test_configuration_change_rejected_before_next_model_call(inputs):
    adapter, registry = system(inputs)
    adapter.recipe.settings.top_k = 999
    with pytest.raises(controlled.SystemOperationalError):
        adapter.answer("Explain.")
    assert registry.primary_calls == registry.fast.calls == 0


def test_unavailable_s4_tool_cannot_silently_become_s3(inputs, monkeypatch):
    monkeypatch.setattr(controlled, "build_graph_query_tool", lambda *a, **k: None)
    with pytest.raises(ResourceNotReady, match="required_graph_tool"):
        system(inputs, recipe_name="s4")


def test_no_judge_ablation_makes_no_judge_call(inputs, monkeypatch):
    monkeypatch.setattr(
        controlled, "build_graph_query_tool", lambda *a, **k: SimpleNamespace(_text2cypher=object())
    )
    adapter, registry = system(inputs, recipe_name="no_judge")
    assert adapter.answer("Explain.").text
    assert registry.judge_calls == 0


def test_diagnostic_context_propagates_through_nested_event_loop_thread():
    async def nested():
        report_degradation("fixture", "inside_thread")
        return 7

    async def outer():
        return run_sync(nested())

    with capture_degradations() as events:
        assert asyncio.run(outer()) == 7
    assert events == [{"component": "fixture", "code": "inside_thread", "error_type": None}]
    report_degradation("fixture", "outside_capture")
    assert len(events) == 1


@pytest.mark.parametrize("status", ["error", "rejected"])
def test_text2cypher_failure_is_visible_even_when_a_template_returns_rows(status):
    from backend.infrastructure.tools.graph_tool import GraphQueryTool
    from backend.infrastructure.tools.text2cypher import Text2CypherResult

    async def generate(question):
        return Text2CypherResult(question, None, status=status, attempts=2)

    tool = GraphQueryTool(
        SimpleNamespace(run=generate),
        SimpleNamespace(read=lambda *a: [{"material": "synthetic", "value": 100}]),
    )
    with capture_degradations() as events:
        answer = tool.query("Which cathodes have the highest capacity?")
    assert answer.method.startswith("template:") and answer.rows[0]["value"] == 100
    assert events == [{"component": "text2cypher", "code": status, "error_type": None}]


@pytest.mark.parametrize("status", ["ok", "unanswerable"])
def test_text2cypher_empty_or_unanswerable_is_not_an_operational_failure(status):
    from backend.infrastructure.tools.graph_tool import GraphQueryTool
    from backend.infrastructure.tools.text2cypher import Text2CypherResult

    async def generate(question):
        return Text2CypherResult(question, None, status=status, attempts=1)

    tool = GraphQueryTool(SimpleNamespace(run=generate), SimpleNamespace(read=lambda *a: []))
    with capture_degradations() as events:
        answer = tool.query("Which cathodes have the highest capacity?")
    assert answer.status == "empty" and events == []


@pytest.mark.parametrize("scores", [[1.0], [float("nan"), 1.0]])
def test_bad_reranker_vectors_preserve_api_fallback_but_emit_diagnostics(monkeypatch, scores):
    from backend.infrastructure.retrieval import rerank

    docs = [Document(page_content="one"), Document(page_content="two")]
    monkeypatch.setattr(
        rerank, "get_cross_encoder", lambda *a: SimpleNamespace(predict=lambda pairs: scores)
    )
    with capture_degradations() as events:
        assert rerank_documents("q", docs, "fixture", top_k=2) == docs
    assert events[0]["component"] == "reranker" and events[0]["error_type"] == "ValueError"


def test_missing_bound_index_stops_preflight_before_model_or_database_construction(
    inputs, monkeypatch
):
    from backend.infrastructure.eval import controlled_resources as resources

    protocol, credentials = inputs
    (protocol.bound_index_dir / "manifest.json").unlink()
    monkeypatch.setattr(
        resources, "Neo4jGraphStore", lambda *a: pytest.fail("must fail before DB construction")
    )
    with pytest.raises(ResourceNotReady, match="bound_index_manifest_missing"):
        preflight(protocol, compile_controlled(protocol, "s3", credentials))


def graph_fixture(tmp_path):
    nodes = tmp_path / "nodes.jsonl"
    edges = tmp_path / "edges.jsonl"
    rows = [
        {
            "id": "Publication:P1",
            "_label": "Publication",
            "_key": "P1",
            "title": "source",
            "graph_version": "fixture",
        },
        {
            "id": "Material:M1",
            "_label": "Material",
            "_key": "M1",
            "label": "sample",
            "graph_version": "fixture",
        },
    ]
    nodes.write_text("".join(json.dumps(r) + "\n" for r in rows))
    edges.write_text(
        json.dumps({"source": "Material:M1", "relation": "REPORTED_IN", "target": "Publication:P1"})
        + "\n"
    )
    expected, relations = expected_graph(nodes, edges)
    data = [{"labels": [label], "props": dict(props)} for (label, key), props in expected.items()]
    rels = [
        {
            "source_labels": [a[0]],
            "source_key": a[1],
            "relation": r,
            "target_labels": [b[0]],
            "target_key": b[1],
            "props": json.loads(p),
        }
        for (a, r, b, p), count in relations.items()
        for _ in range(count)
    ]
    return nodes, edges, data, rels


@pytest.mark.parametrize(
    "mutation", ["none", "changed_quote", "extra_version", "edge_property", "duplicate_edge"]
)
def test_database_requires_exact_bound_content_not_only_matching_counts(tmp_path, mutation):
    nodes, edges, data, rels = graph_fixture(tmp_path)
    if mutation == "changed_quote":
        data[0]["props"]["title"] = "different source"
    elif mutation == "extra_version":
        data.append(
            {"labels": ["Publication"], "props": {"pub_id": "other", "graph_version": "old"}}
        )
    elif mutation == "edge_property":
        rels[0]["props"]["quote"] = "fabricated"
    elif mutation == "duplicate_edge":
        rels.append(rels[0])
    reader = SimpleNamespace(read=lambda cypher: data if cypher.startswith("MATCH (n)") else rels)
    if mutation == "none":
        result = verify_database(reader, nodes, edges)
        assert (
            result["nodes"] == 2
            and result["edges"] == 1
            and result["dedicated_database_matches_bound_graph"]
        )
    else:
        with pytest.raises(ResourceNotReady):
            verify_database(reader, nodes, edges)


def test_unparseable_judge_response_is_visible_in_controlled_execution(inputs):
    adapter, registry = system(inputs)
    original = registry.invoke

    def invoke(role, messages):
        return AIMessage(content="not JSON") if role is ChatRole.JUDGE else original(role, messages)

    registry.invoke = invoke
    with pytest.raises(controlled.SystemOperationalError):
        adapter.answer("Explain.")
    assert any(
        event["component"] == "judge" and event["code"] == "unparseable_response"
        for event in adapter.metadata["executions"][0]["degradations"]
    )


def test_graph_tool_runtime_error_is_not_silently_scored_as_an_answer(inputs, monkeypatch):
    def fail(question):
        raise RuntimeError("synthetic database failure")

    monkeypatch.setattr(
        controlled,
        "build_graph_query_tool",
        lambda *a, **k: SimpleNamespace(_text2cypher=object(), query=fail),
    )
    adapter, _ = system(inputs, recipe_name="s4")
    with pytest.raises(controlled.SystemOperationalError):
        adapter.answer("Which cathodes exceed 150 mAh/g at 1C?")
    assert any(
        event["component"] == "graph_query"
        for event in adapter.metadata["executions"][0]["degradations"]
    )


def test_controlled_graph_row_binding_rejects_forged_value_before_evidence_use(inputs, monkeypatch):
    from backend.infrastructure.eval.graph_query_binding import BoundGraphRowAttestor
    from backend.infrastructure.graph.kg_store import write_graph_files
    from backend.infrastructure.graph.source_measurements import SourceMeasurementGraphBuilder
    from backend.workflows.research.nodes.graph_query import GraphQueryResult

    protocol, credentials = inputs
    builder = SourceMeasurementGraphBuilder(graph_version="fixture")
    builder.add_source_measurement(
        {
            "paper_id": "P1",
            "material_mention": "NVP",
            "formula": "Na3V2(PO4)3",
            "property": "specific_capacity",
            "value": 120,
            "unit": "mAh/g",
            "evidence_quote": "NVP delivered 120 mAh/g.",
            "grounding_status": "pass",
            "chunk_id": "c1",
        },
        source_input_sha256="a" * 64,
        source_line_number=1,
    )
    files = write_graph_files(builder.graph, protocol.graph_nodes.path.parent)
    data = protocol.model_dump(mode="json")
    data["graph_nodes"] = bound(files["nodes"])
    data["graph_edges"] = bound(files["edges"])
    protocol = ControlledProtocol.model_validate(data)
    expected = next(iter(BoundGraphRowAttestor(files["nodes"], files["edges"]).expected.values()))
    forged = {**expected, "value": 987654321}
    monkeypatch.setattr(
        controlled,
        "build_graph_query_tool",
        lambda *a, **k: SimpleNamespace(
            _text2cypher=object(),
            query=lambda _: GraphQueryResult("ok", [forged], method="fixture"),
        ),
    )
    adapter, registry = system((protocol, credentials), recipe_name="s4", database_verified=True)
    with pytest.raises(controlled.SystemOperationalError):
        adapter.answer("Which cathodes exceed 150 mAh/g at 1C?")
    trace = adapter.metadata["executions"][0]
    assert trace["graph_query_rows"][0]["status"] == "failed"
    assert trace["graph_query_rows"][0]["error_type"] == "GraphQueryBindingError"
    assert all("987654321" not in str(message) for message in registry.messages)


def test_configured_figure_index_failure_emits_diagnostics(tmp_path):
    from backend.infrastructure.retrieval.figure_index import search_indexed_figure_documents

    with capture_degradations() as events:
        assert search_indexed_figure_documents("XRD", tmp_path / "missing") == []
    assert events[0]["component"] == "figure_retrieval"


def test_successful_resource_gate_runs_both_local_retrieval_heads_and_model_checks(
    inputs, monkeypatch
):
    from backend.infrastructure.eval.workflow_protocol import canonical_sha
    from backend.infrastructure.retrieval import bound_index_store, graph_entity_linking, rerank

    protocol, credentials = inputs
    calls = []
    index = SimpleNamespace(
        manifest={
            "encoding_contract_sha256": canonical_sha({}),
            "collection_name": "fixture",
            "rows": 3,
        },
        contract={"corpus_manifest_sha256": protocol.corpus_manifest.sha256},
        search=lambda query, **kwargs: calls.append(kwargs["channel"]) or [],
    )
    monkeypatch.setattr(bound_index_store, "runtime_index", lambda runtime: index)
    monkeypatch.setattr(
        rerank,
        "get_cross_encoder",
        lambda *a: SimpleNamespace(predict=lambda pairs: [0.5] * len(pairs)),
    )
    monkeypatch.setattr(
        graph_entity_linking,
        "build_local_graph_embedder",
        lambda path: lambda texts: [[1.0, 0.0] for _ in texts],
    )
    ready = preflight(protocol, compile_controlled(protocol, "s3", credentials))
    assert calls == ["dense", "sparse"]
    assert ready.reader is None and set(ready.metadata["model_checks"]) == {
        "reranker",
        "graph_entity",
    }
    assert ready.metadata["model_api_calls"] == 0 and ready.metadata["quality_certified"] is False


def write_cli_inputs(inputs, tmp_path):
    protocol, credentials = inputs
    config = tmp_path / "protocol.json"
    config.write_text(protocol.model_dump_json())
    env = tmp_path / "credentials.env"
    env.write_text("\n".join(f"{k}={v}" for k, v in credentials.items()))
    benchmark = tmp_path / "benchmark.jsonl"
    benchmark.write_text(
        BenchmarkItem(
            id="synthetic",
            category="mechanism",
            split="dev",
            question="Explain.",
            rubric=["hidden-reference-do-not-leak"],
            expected_papers=["P1"],
        ).model_dump_json()
        + "\n"
    )
    review = tmp_path / "synthetic_signoff.json"
    review.write_text(
        json.dumps(
            {
                "schema": "qa_benchmark_review_signoff_v1",
                "human_review_completed": True,
                "benchmark_sha256": sha(benchmark),
                "reviewer": "synthetic fixture only, not a real signoff",
                "reviewed_at": "2000-01-01T00:00:00+00:00",
            }
        )
    )
    return config, env, benchmark, review


def test_cli_default_resource_check_never_constructs_generation_clients(
    inputs, tmp_path, monkeypatch
):
    from scripts import run_controlled_qa as cli

    config, env, _, _ = write_cli_inputs(inputs, tmp_path)
    monkeypatch.setattr(
        cli,
        "preflight",
        lambda *a: ReadyResources(
            None, None, {"fixture_only": True, "operational_resources_verified": True}
        ),
    )
    monkeypatch.setattr(
        cli,
        "ControlledWorkflowSystem",
        lambda *a: pytest.fail("default mode must not construct model clients"),
    )
    out = tmp_path / "check"
    assert (
        cli.main(
            [
                "--protocol",
                str(config),
                "--recipe",
                "s3",
                "--env-file",
                str(env),
                "--out-dir",
                str(out),
            ]
        )
        == 0
    )
    manifest = json.loads((out / "run_manifest.json").read_text())
    assert (
        manifest["status"] == "resources_verified_generation_not_started"
        and manifest["model_api_calls"] == 0
    )
    assert not list(out.glob("*.jsonl"))


def test_cli_explicit_fixture_execution_uses_shared_bound_scorer_without_reference_leak(
    inputs, tmp_path, monkeypatch
):
    from scripts import run_controlled_qa as cli

    config, env, benchmark, review = write_cli_inputs(inputs, tmp_path)
    adapter, registry = system(inputs)
    adapter.finish_validation = lambda: None
    monkeypatch.setattr(cli, "preflight", lambda *a: adapter.ready)
    monkeypatch.setattr(cli, "ControlledWorkflowSystem", lambda *a: adapter)
    out = tmp_path / "run"
    assert (
        cli.main(
            [
                "--protocol",
                str(config),
                "--recipe",
                "s3",
                "--env-file",
                str(env),
                "--out-dir",
                str(out),
                "--run-with-model-calls",
                "--benchmark",
                str(benchmark),
                "--benchmark-review",
                str(review),
            ]
        )
        == 0
    )
    manifest = json.loads((out / "run_manifest.json").read_text())
    result = json.loads(next(out.glob("*.jsonl")).read_text())
    assert manifest["status"] == "completed" and result["cited_papers"] == ["P1"]
    assert result["benchmark_items_n"] == 1 and result["system_name"] == adapter.name
    assert "hidden-reference-do-not-leak" not in str(registry.messages)
    assert manifest["system_metadata"]["construction_mode"] == "test_fixture"
    assert manifest["model_api_calls"] is None and result["cost_tokens"] is None
    trace_path = out / "traces/0001.json"
    assert json.loads(trace_path.read_text()) == manifest["system_metadata"]["executions"][0]
    assert manifest["artifacts_sha256"]["traces/0001.json"] == sha(trace_path)


def test_cli_trace_write_failure_cannot_produce_a_successful_run(inputs, tmp_path, monkeypatch):
    from scripts import run_controlled_qa as cli

    config, env, benchmark, review = write_cli_inputs(inputs, tmp_path)
    adapter, registry = system(inputs)
    monkeypatch.setattr(cli, "preflight", lambda *a: adapter.ready)
    monkeypatch.setattr(cli, "ControlledWorkflowSystem", lambda *a: adapter)
    original_write = cli.write_json

    def write(path, payload):
        if path.parent.name == "traces":
            raise OSError("synthetic trace write failure")
        original_write(path, payload)

    monkeypatch.setattr(cli, "write_json", write)
    out = tmp_path / "run"
    with pytest.raises(controlled.SystemOperationalError):
        cli.main(
            [
                "--protocol",
                str(config),
                "--recipe",
                "s3",
                "--env-file",
                str(env),
                "--out-dir",
                str(out),
                "--run-with-model-calls",
                "--benchmark",
                str(benchmark),
                "--benchmark-review",
                str(review),
            ]
        )
    manifest = json.loads((out / "run_manifest.json").read_text())
    assert manifest["status"] == "failed" and manifest["model_api_calls"] is None
    assert registry.primary_calls == 1
    assert manifest["system_metadata"]["executions"][0]["persistence_error_type"] == "OSError"
    assert not list(out.glob("*.jsonl")) and not (out / "summary.json").exists()


def test_resource_failure_after_execution_does_not_claim_zero_calls(inputs, tmp_path, monkeypatch):
    from scripts import run_controlled_qa as cli

    config, env, benchmark, review = write_cli_inputs(inputs, tmp_path)
    adapter, _ = system(inputs)

    def changed():
        raise ResourceNotReady("database_node_content_mismatch")

    adapter.finish_validation = changed
    monkeypatch.setattr(cli, "preflight", lambda *a: adapter.ready)
    monkeypatch.setattr(cli, "ControlledWorkflowSystem", lambda *a: adapter)
    out = tmp_path / "run"
    assert (
        cli.main(
            [
                "--protocol",
                str(config),
                "--recipe",
                "s3",
                "--env-file",
                str(env),
                "--out-dir",
                str(out),
                "--run-with-model-calls",
                "--benchmark",
                str(benchmark),
                "--benchmark-review",
                str(review),
            ]
        )
        == 2
    )
    manifest = json.loads((out / "run_manifest.json").read_text())
    assert manifest["status"] == "failed_after_execution" and manifest["model_api_calls"] is None
    assert manifest["system_metadata"]["executions"][0]["raw_answer_not_yet_scored"]
    assert not list(out.glob("*.jsonl"))


@pytest.mark.parametrize("mutation", ["not_reviewed", "wrong_sha", "future_date"])
def test_invalid_review_stops_before_resource_or_model_construction(
    inputs, tmp_path, monkeypatch, mutation
):
    from scripts import run_controlled_qa as cli

    config, env, benchmark, review = write_cli_inputs(inputs, tmp_path)
    data = json.loads(review.read_text())
    if mutation == "not_reviewed":
        data["human_review_completed"] = False
    elif mutation == "wrong_sha":
        data["benchmark_sha256"] = "0" * 64
    else:
        data["reviewed_at"] = "2999-01-01T00:00:00+00:00"
    review.write_text(json.dumps(data))
    monkeypatch.setattr(
        cli,
        "preflight",
        lambda *a: pytest.fail("bad review must fail before resource construction"),
    )
    out = tmp_path / "run"
    with pytest.raises(ValueError):
        cli.main(
            [
                "--protocol",
                str(config),
                "--recipe",
                "s3",
                "--env-file",
                str(env),
                "--out-dir",
                str(out),
                "--run-with-model-calls",
                "--benchmark",
                str(benchmark),
                "--benchmark-review",
                str(review),
            ]
        )
    assert not out.exists()


def test_cleanup_failure_still_writes_an_honest_manifest(inputs, tmp_path, monkeypatch):
    from scripts import run_controlled_qa as cli

    config, env, _, _ = write_cli_inputs(inputs, tmp_path)

    def fail():
        raise RuntimeError("synthetic-close-error")

    ready = ReadyResources(None, SimpleNamespace(close=fail), {"fixture_only": True})
    monkeypatch.setattr(cli, "preflight", lambda *a: ready)
    out = tmp_path / "check"
    with pytest.raises(RuntimeError, match="cleanup failed"):
        cli.main(
            [
                "--protocol",
                str(config),
                "--recipe",
                "s3",
                "--env-file",
                str(env),
                "--out-dir",
                str(out),
            ]
        )
    result = json.loads((out / "run_manifest.json").read_text())
    assert (
        result["status"] == "resource_cleanup_failed"
        and result["cleanup_error_type"] == "RuntimeError"
    )
