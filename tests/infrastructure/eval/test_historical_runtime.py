from __future__ import annotations

import hashlib
import io
import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage, messages_to_dict

from backend.infrastructure.eval import historical_runtime as module
from backend.infrastructure.eval.controlled_workflow import SystemOperationalError
from backend.infrastructure.eval.historical_runtime import (
    HistoricalRuntimeProtocol,
    HistoricalWorkflowSystem,
)
from backend.infrastructure.eval.historical_runtime_child import publication_relation_observer
from backend.infrastructure.eval.qa_eval import BenchmarkItem
from backend.infrastructure.eval.qa_runner import SystemAnswer


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def protocol(tmp_path):
    def binding(folder, name):
        path = tmp_path / folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("{}\n")
        return {"path": str(path), "sha256": sha(path)}

    def role(model, family):
        return {
            "model": model,
            "family": family,
            "api_key_env": "TEST_KEY",
            "base_url_env": "TEST_URL",
        }

    root = Path(__file__).resolve().parents[3]
    common = {
        "schema_version": "controlled_workflow_protocol_v1",
        "primary": role("fixture-main", "qwen"),
        "fast": role("fixture-fast", "qwen"),
        "judge": role("fixture-judge", "deepseek"),
        "corpus_manifest": binding("corpus", "manifest.json"),
        "graph_nodes": binding("graph", "nodes.jsonl"),
        "graph_edges": binding("graph", "edges.jsonl"),
        "aliases": {"path": str(root / "data/kg/aliases.csv"), "sha256": "a" * 64},
        "encoding_contract": binding("encoding", "contract.json"),
        "processed_dir": str(tmp_path / "corpus"),
        "chroma_dir": str(tmp_path / "index/chroma"),
        "bound_index_dir": str(tmp_path / "index"),
        "collection_name": "synthetic",
        "embedding_model_dir": str(tmp_path / "model"),
        "reranker_model_dir": str(tmp_path / "model"),
        "graph_entity_model_dir": str(tmp_path / "model"),
        "reranker_files_sha256": {"marker": "a" * 64},
        "graph_entity_files_sha256": {"marker": "a" * 64},
    }
    return HistoricalRuntimeProtocol.model_validate(
        {
            "schema_version": "historical_controlled_workflow_v1",
            "source_manifest": binding("source", "manifest.json"),
            "inputs_manifest": binding("inputs", "manifest.json"),
            "common": common,
        }
    )


def bare(monkeypatch):
    adapter = HistoricalWorkflowSystem.__new__(HistoricalWorkflowSystem)
    adapter._lock = threading.RLock()
    adapter._buffer = b""
    adapter._failed = False
    adapter._rpc_sequence = 0
    adapter._trace_sink = None
    adapter.timeout_seconds = 0.1
    adapter.metadata = {"executions": []}
    adapter._check_inputs = lambda: None
    adapter._origins = lambda message: None
    adapter.sent = []
    adapter._send = lambda message: adapter.sent.append(message)
    adapter.ready = SimpleNamespace(
        index=SimpleNamespace(
            search=lambda *a, **k: [
                Document(
                    page_content="evidence",
                    metadata={"paper_id": "P1", "chunk_id": "c1", "retrieval_score": 0.9},
                )
            ]
        )
    )
    adapter.score_pairs = lambda pairs: [1.0] * len(pairs)
    adapter.registry = SimpleNamespace(
        get=lambda role: SimpleNamespace(invoke=lambda messages: AIMessage(content="answer"))
    )
    return adapter


def trace():
    return {"provider_calls": [], "diagnostics": []}


def request(operation, payload, sequence=1, diagnostics=None):
    return {
        "operation": operation,
        "payload": payload,
        "sequence": sequence,
        "diagnostics": diagnostics or [],
    }


def test_hyde_is_explicitly_off_and_unknown_protocol_fields_rejected(protocol):
    data = protocol.model_dump(mode="json")
    data["common"]["hyde_enabled"] = True
    with pytest.raises(ValueError, match="HyDE off"):
        HistoricalRuntimeProtocol.model_validate(data)
    data = protocol.model_dump(mode="json")
    data["allow_unreviewed"] = True
    with pytest.raises(ValueError):
        HistoricalRuntimeProtocol.model_validate(data)


def test_fixture_results_cannot_share_native_identity_and_index_changes_change_identity():
    args = ({"protocol": "fixture"}, {"code": "a"}, {"index_manifest_sha256": "a" * 64})
    native = module.execution_name(*args, "native")
    fixture = module.execution_name(*args, "test_fixture")
    changed = module.execution_name(args[0], args[1], {"index_manifest_sha256": "b" * 64}, "native")
    assert native.startswith("s2_public_v05_") and fixture.startswith("s2_fixture_")
    assert len({native, fixture, changed}) == 3


def test_missing_full_index_stops_before_model_or_worker_construction(protocol, monkeypatch):
    monkeypatch.setattr(module, "validate_protocol", lambda *a: {})
    monkeypatch.setattr(module, "get_cross_encoder", lambda *a: pytest.fail("model must not load"))
    monkeypatch.setattr(
        module.subprocess, "Popen", lambda *a, **k: pytest.fail("worker must not start")
    )
    with pytest.raises(module.ResourceNotReady, match="bound_index_manifest_missing"):
        module.preflight_historical(protocol, {})


def test_dense_rpc_preserves_full_evidence_and_score(monkeypatch):
    adapter = bare(monkeypatch)
    execution = trace()
    adapter._serve(request("dense", {"query": "sodium", "top_k": 3}), execution)
    assert adapter.sent[0]["value"] == [
        {
            "page_content": "evidence",
            "metadata": {"paper_id": "P1", "chunk_id": "c1", "retrieval_score": 0.9},
            "score": 0.9,
        }
    ]
    assert execution["provider_calls"][0]["chunks"] == ["c1"]


@pytest.mark.parametrize("scores", [[1.0], [float("nan"), 0.5], [float("inf"), 0.5]])
def test_bad_reranker_score_vectors_are_failed_not_silent_native_truncation(monkeypatch, scores):
    adapter = bare(monkeypatch)
    adapter.score_pairs = lambda pairs: scores
    execution = trace()
    adapter._serve(request("rerank", {"pairs": [["q", "a"], ["q", "b"]]}), execution)
    assert adapter.sent[0]["ok"] is False
    assert execution["provider_calls"][0]["status"] == "failed" and execution["diagnostics"]


def test_model_usage_is_known_only_when_the_response_reports_it(monkeypatch):
    adapter = bare(monkeypatch)
    adapter.registry = SimpleNamespace(
        get=lambda role: SimpleNamespace(
            invoke=lambda messages: AIMessage(
                content="answer",
                usage_metadata={"input_tokens": 2, "output_tokens": 3, "total_tokens": 5},
            )
        )
    )
    execution = trace()
    payload = {
        "role": "primary",
        "purpose": "primary",
        "schema": None,
        "messages": messages_to_dict([HumanMessage(content="question")]),
    }
    adapter._serve(request("model", payload), execution)
    assert (
        adapter.sent[0]["value"] == "answer" and execution["provider_calls"][0]["total_tokens"] == 5
    )
    assert module.response_usage(AIMessage(content="unknown")) is None
    assert module.response_usage(SimpleNamespace(usage_metadata={"total_tokens": True})) is None


def test_original_structured_schema_and_raw_usage_are_forwarded(monkeypatch):
    adapter = bare(monkeypatch)
    captured = {}

    def structured(schema, include_raw):
        captured.update(schema=schema, include_raw=include_raw)
        return SimpleNamespace(
            invoke=lambda messages: {
                "parsed": {"task_type": "fact_qa"},
                "raw": AIMessage(content="{}"),
                "parsing_error": None,
            }
        )

    adapter.registry = SimpleNamespace(
        get=lambda role: SimpleNamespace(with_structured_output=structured)
    )
    execution = trace()
    schema = {"title": "OriginalPlanSchema", "type": "object"}
    adapter._serve(
        request(
            "model",
            {
                "role": "fast",
                "purpose": "fast",
                "schema": schema,
                "messages": messages_to_dict([HumanMessage(content="question")]),
            },
        ),
        execution,
    )
    assert captured == {"schema": schema, "include_raw": True}
    assert adapter.sent[0]["value"] == {"task_type": "fact_qa"}
    assert execution["provider_calls"][0]["total_tokens"] is None


def test_text_content_blocks_reach_the_original_message_parser_unchanged(monkeypatch):
    adapter = bare(monkeypatch)
    content = [{"type": "text", "text": "original text shape"}]
    adapter.registry = SimpleNamespace(
        get=lambda role: SimpleNamespace(invoke=lambda messages: AIMessage(content=content))
    )
    adapter._serve(
        request(
            "model",
            {
                "role": "primary",
                "purpose": "primary",
                "schema": None,
                "messages": messages_to_dict([HumanMessage(content="question")]),
            },
        ),
        trace(),
    )
    assert adapter.sent[0]["ok"] is True and adapter.sent[0]["value"] == content


def test_failure_or_native_warning_prevents_another_paid_model_attempt(monkeypatch):
    adapter = bare(monkeypatch)
    count = []
    adapter.registry = SimpleNamespace(get=lambda *a: count.append("unexpected"))
    execution = trace()
    adapter._serve(
        request(
            "model",
            {"role": "primary"},
            diagnostics=[{"component": "planner", "code": "native_warning"}],
        ),
        execution,
    )
    assert not count and adapter.sent[0]["ok"] is False


def test_provider_exception_messages_cannot_leak_to_results(monkeypatch):
    adapter = bare(monkeypatch)

    def fail(*a):
        raise RuntimeError("synthetic-secret-provider-error")

    adapter.registry = SimpleNamespace(get=fail)
    execution = trace()
    adapter._serve(
        request(
            "model",
            {
                "role": "primary",
                "purpose": "primary",
                "schema": None,
                "messages": messages_to_dict([HumanMessage(content="question")]),
            },
        ),
        execution,
    )
    assert "synthetic-secret-provider-error" not in json.dumps([execution, adapter.sent])


def test_rpc_sequence_replay_invalidates_worker_before_service(monkeypatch):
    adapter = bare(monkeypatch)
    with pytest.raises(SystemOperationalError, match="sequence_mismatch"):
        adapter._serve(request("dense", {}, sequence=2), trace())
    assert adapter._failed and not adapter.sent


def test_graph_source_observer_preserves_native_lines_and_excludes_text_only_ids():
    publications = set()
    graph = SimpleNamespace(
        nodes={
            "m": {"type": "material", "label": "P99 --[reported_in]--> P999"},
            "p": {"type": "source", "label": "P1"},
        }
    )

    def original(lines, seen, graph, source, target, relation):
        lines.append((source, target, relation))

    observer = publication_relation_observer(original, publications)
    lines = []
    observer(lines, set(), graph, "m", "p", "reported_in")
    assert lines == [("m", "p", "reported_in")] and publications == {"P1"}
    publications.clear()
    observer([None] * 30, set(), graph, "m", "p", "reported_in")
    assert publications == set()  # Native renderer keeps only its first thirty lines.
    observer([], set(), graph, "m", "m", "has_property")
    assert publications == set()


def test_correct_hash_of_an_unrelated_module_cannot_replace_native_workflow_origins(monkeypatch):
    adapter = bare(monkeypatch)
    adapter._source_hashes = {"backend/fixture.py": "a" * 64}
    with pytest.raises(SystemOperationalError, match="origin_mismatch"):
        HistoricalWorkflowSystem._origins(
            adapter,
            {
                "origins": {
                    "backend.fixture": {"relative_path": "backend/fixture.py", "sha256": "a" * 64}
                }
            },
        )
    assert adapter._failed


def test_multiple_buffered_frames_do_not_wait_for_another_os_read(monkeypatch):
    adapter = bare(monkeypatch)
    adapter._buffer = b'{"type":"one"}\n{"type":"two"}\n'
    monkeypatch.setattr(
        module.select, "select", lambda *a: pytest.fail("buffer already has full frames")
    )
    assert adapter._receive(time.monotonic())["type"] == "one"
    assert adapter._receive(time.monotonic())["type"] == "two"


def test_invalid_json_frame_invalidates_worker(monkeypatch):
    adapter = bare(monkeypatch)
    adapter._buffer = b"not JSON\n"
    with pytest.raises(SystemOperationalError, match="invalid_json_frame"):
        adapter._receive(time.monotonic())
    assert adapter._failed


def test_actual_message_framing_is_unicode_json_and_bounded(monkeypatch):
    adapter = bare(monkeypatch)
    adapter._process = SimpleNamespace(stdin=io.BytesIO())
    HistoricalWorkflowSystem._send(adapter, {"text": "原始引文"})
    assert json.loads(adapter._process.stdin.getvalue()) == {"text": "原始引文"}
    monkeypatch.setattr(module, "MAX_FRAME", 5)
    with pytest.raises(SystemOperationalError, match="too_large"):
        HistoricalWorkflowSystem._send(adapter, {"too": "large"})


def test_explicit_unused_and_unknown_citations_and_trace_persistence(monkeypatch):
    adapter = bare(monkeypatch)
    persisted = []
    adapter.set_trace_sink(lambda n, value: persisted.append((n, value)))
    adapter._receive = lambda deadline: {
        "type": "answer",
        "ok": True,
        "text": "Claim [[paper:P1]] and [[paper:P9]].",
        "allowed_papers": ["P1", "P2"],
        "diagnostics": [],
    }
    result = adapter.answer("question")
    assert result.cited_papers == ["P1", "unresolved:P9"] and result.cost_tokens == 0
    assert persisted[0][0] == 1 and persisted[0][1]["status"] == "completed"


def test_historical_rpc_uses_the_durable_ledger_and_strict_returned_usage(monkeypatch):
    adapter = bare(monkeypatch)
    adapter.registry = SimpleNamespace(
        get=lambda role: SimpleNamespace(
            invoke=lambda _: AIMessage(
                content="answer",
                usage_metadata={"input_tokens": 2, "output_tokens": 3, "total_tokens": 5},
            )
        )
    )
    payload = {
        "role": "primary",
        "purpose": "primary",
        "schema": None,
        "messages": messages_to_dict([HumanMessage(content="question")]),
    }
    frames = iter(
        [
            {"type": "rpc", **request("model", payload)},
            {
                "type": "answer",
                "ok": True,
                "text": "answer",
                "allowed_papers": [],
                "diagnostics": [],
            },
        ]
    )
    adapter._receive = lambda deadline: next(frames)
    saved = []
    adapter.set_usage_sink(lambda q, n, call: saved.append((q, n, dict(call))))
    result = adapter.answer("question")
    assert result.cost_tokens == 5
    assert [row[2]["status"] for row in saved] == ["started", "returned"]
    assert adapter.metadata["executions"][0]["usage_summary"]["total_tokens"] == 5


def test_historical_inconsistent_usage_is_not_accepted():
    response = SimpleNamespace(
        usage_metadata={"total_tokens": 5, "input_tokens": 2, "output_tokens": 9}
    )
    assert module.response_usage(response) is None


def test_trace_write_failure_invalidates_following_calls(monkeypatch):
    adapter = bare(monkeypatch)

    def fail(*args):
        raise OSError("synthetic storage failure")

    adapter.set_trace_sink(fail)
    adapter._receive = lambda deadline: {
        "type": "answer",
        "ok": True,
        "text": "answer",
        "allowed_papers": [],
        "diagnostics": [],
    }
    with pytest.raises(SystemOperationalError, match="trace_persistence_failed"):
        adapter.answer("question")
    assert adapter._failed and adapter.metadata["executions"][0]["status"] == "operational_error"


def cli_files(protocol, tmp_path):
    config = tmp_path / "protocol.json"
    config.write_text(protocol.model_dump_json())
    benchmark = tmp_path / "benchmark.jsonl"
    benchmark.write_text(
        BenchmarkItem(
            id="synthetic-only",
            category="mechanism",
            split="dev",
            question="Explain.",
            rubric=["hidden_reference_do_not_leak"],
            expected_papers=["P1"],
        ).model_dump_json()
        + "\n"
    )
    review = tmp_path / "synthetic_review.json"
    review.write_text(
        json.dumps(
            {
                "schema": "qa_benchmark_review_signoff_v1",
                "human_review_completed": True,
                "reviewer": "synthetic fixture only; not human review",
                "reviewed_at": "2000-01-01T00:00:00+00:00",
                "benchmark_sha256": sha(benchmark),
            }
        )
    )
    out = tmp_path / "run"
    args = [
        "--protocol",
        str(config),
        "--env-file",
        str(tmp_path / "none.env"),
        "--out-dir",
        str(out),
    ]
    return args, benchmark, review, out


def test_cli_default_cannot_construct_generation_system(protocol, tmp_path, monkeypatch):
    from scripts import run_historical_qa as cli

    args, _, _, out = cli_files(protocol, tmp_path)
    monkeypatch.setattr(
        cli, "preflight_historical", lambda *a: SimpleNamespace(metadata={"fixture_only": True})
    )
    monkeypatch.setattr(
        cli, "HistoricalWorkflowSystem", lambda *a: pytest.fail("default must not execute")
    )
    assert cli.main(args) == 0
    report = json.loads((out / "run_manifest.json").read_text())
    assert (
        report["status"] == "resources_verified_generation_not_started"
        and report["model_api_calls"] == 0
    )
    assert not list(out.glob("*.jsonl"))


@pytest.mark.parametrize("post_failure", [False, True])
def test_cli_shared_scoring_or_post_run_failure_is_bound_and_honest(
    protocol, tmp_path, monkeypatch, post_failure
):
    from scripts import run_historical_qa as cli

    args, benchmark, review, out = cli_files(protocol, tmp_path)

    class FixtureSystem:
        name = "synthetic_historical_only"
        metadata = {"construction_mode": "test_fixture", "executions": []}

        def __init__(self, *a):
            pass

        def set_trace_sink(self, sink):
            self.sink = sink

        def set_usage_sink(self, sink):
            self.usage_sink = sink

        def answer(self, question):
            assert "hidden_reference_do_not_leak" not in question
            self.sink(1, {"fixture_only": True})
            return SystemAnswer("Answer.", ["P1"], None)

        def finish_validation(self):
            if post_failure:
                raise module.ResourceNotReady("changed_after_calls")

        def close(self):
            pass

    monkeypatch.setattr(
        cli, "preflight_historical", lambda *a: SimpleNamespace(metadata={"fixture_only": True})
    )
    monkeypatch.setattr(cli, "HistoricalWorkflowSystem", FixtureSystem)
    code = cli.main(
        args
        + [
            "--run-with-model-calls",
            "--benchmark",
            str(benchmark),
            "--benchmark-review",
            str(review),
        ]
    )
    report = json.loads((out / "run_manifest.json").read_text())
    assert report["model_api_calls"] is None
    assert report["artifacts_sha256"]["traces/0001.json"] == sha(out / "traces/0001.json")
    if post_failure:
        assert (
            code == 2
            and report["status"] == "failed_after_execution"
            and not list(out.glob("*.jsonl"))
        )
    else:
        result = json.loads(next(out.glob("*.jsonl")).read_text())
        assert code == 0 and report["status"] == "completed"
        assert (
            result["benchmark_items_n"] == 1
            and result["cited_papers"] == ["P1"]
            and result["cost_tokens"] is None
        )


def test_invalid_review_cannot_reach_preflight(protocol, tmp_path, monkeypatch):
    from scripts import run_historical_qa as cli

    args, benchmark, review, out = cli_files(protocol, tmp_path)
    content = json.loads(review.read_text())
    content["human_review_completed"] = False
    review.write_text(json.dumps(content))
    monkeypatch.setattr(
        cli, "preflight_historical", lambda *a: pytest.fail("unreviewed must stop first")
    )
    with pytest.raises(ValueError):
        cli.main(
            args
            + [
                "--run-with-model-calls",
                "--benchmark",
                str(benchmark),
                "--benchmark-review",
                str(review),
            ]
        )
    assert not out.exists()
