from __future__ import annotations

import json
import os
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage

from backend.infrastructure.eval import simple_baselines as module
from backend.infrastructure.eval.qa_eval import BenchmarkItem
from backend.infrastructure.eval.qa_response import response_text
from backend.infrastructure.eval.qa_runner import run_benchmark
from backend.infrastructure.ingestion.retrieval_corpus import SCHEMA, file_sha
from scripts import run_simple_baselines as cli


@pytest.fixture
def protocol(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    origin = tmp_path / "source.txt"
    origin.write_text("Synthetic source, not a real scientific observation.")
    chunk = corpus / "chunk_preview.jsonl"
    chunk.write_text(
        json.dumps(
            {
                "page_content": "Na3V2(PO4)3 capacity 130 mAh/g at 1C.",
                "metadata": {
                    "chunk_id": "c1",
                    "paper_id": "P1",
                    "page": 1,
                    "chunk_text_sha256": "a" * 64,
                    "source_completeness": "synthetic",
                    "source_title": "Synthetic source",
                },
            }
        )
        + "\n"
    )
    manifest = corpus / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema": SCHEMA,
                "chunks": 1,
                "indexed_papers": 1,
                "artifacts_sha256": {chunk.name: file_sha(chunk)},
                "inputs_sha256": {str(origin): file_sha(origin)},
            }
        )
    )

    def role(model, family="qwen"):
        return {
            "model": model,
            "family": family,
            "api_key_env": "BASELINE_KEY",
            "base_url_env": "BASELINE_URL",
        }

    def bound(path):
        return {"path": str(path), "sha256": file_sha(path) if path.is_file() else "a" * 64}

    common = {
        "schema_version": "controlled_workflow_protocol_v1",
        "primary": role("fixture-common"),
        "fast": role("fixture-fast"),
        "judge": role("fixture-judge", "deepseek"),
        "corpus_manifest": bound(manifest),
        "graph_nodes": bound(tmp_path / "graph/nodes.jsonl"),
        "graph_edges": bound(tmp_path / "graph/edges.jsonl"),
        "aliases": bound(module.ROOT / "data/kg/aliases.csv"),
        "processed_dir": str(corpus),
        "chroma_dir": str(tmp_path / "index/chroma"),
        "collection_name": "fixture",
        "embedding_model_dir": str(tmp_path / "model"),
        "reranker_model_dir": str(tmp_path / "model"),
        "graph_entity_model_dir": str(tmp_path / "model"),
        "encoding_contract": bound(tmp_path / "encoding/contract.json"),
        "bound_index_dir": str(tmp_path / "index"),
        "reranker_files_sha256": {"marker": "a" * 64},
        "graph_entity_files_sha256": {"marker": "a" * 64},
    }
    common_path = tmp_path / "common.json"
    common_path.write_text(json.dumps(common))
    return module.BaselineProtocol.model_validate(
        {
            "schema_version": "controlled_simple_baselines_v1",
            "common_protocol": bound(common_path),
            "plan_s0": role("qwen-plus"),
        }
    )


def model_factory(content="130 mAh/g", usage=None, calls=None):
    def invoke(messages):
        if calls is not None:
            calls.append(messages)
        return AIMessage(content=content, usage_metadata=usage)

    return lambda: SimpleNamespace(invoke=invoke)


@pytest.mark.parametrize(
    "content,expected",
    [
        ("130", "130"),
        ([{"type": "text", "text": "130"}, " mAh/g"], "130 mAh/g"),
        ([{"type": "reasoning", "text": "private"}, {"type": "output_text", "text": "130"}], "130"),
    ],
)
def test_text_blocks_are_rendered_as_text_without_reasoning_or_python_repr(content, expected):
    assert response_text(SimpleNamespace(content=content)) == expected


@pytest.mark.parametrize(
    "content", [None, 42, [{"type": "text", "text": 42}], [{"type": "unknown"}]]
)
def test_unsupported_content_is_a_failed_item(content):
    with pytest.raises(ValueError):
        response_text(SimpleNamespace(content=content))


def test_literal_plan_and_same_generator_control_are_separate_and_environment_is_ignored(
    protocol, monkeypatch
):
    monkeypatch.setenv("CHAT_PRIMARY_MODEL", "ambient-unapproved-model")
    monkeypatch.setenv("TEMPERATURE", "0.99")
    plan = module.prepare_baseline(protocol, "s0_plan", {})
    common = module.prepare_baseline(protocol, "s0_common", {})
    assert plan.settings.chat_primary_model == "qwen-plus"
    assert common.settings.chat_primary_model == "fixture-common"
    assert plan.settings.temperature == common.settings.temperature == 0.1
    native = module.ControlledBaselineSystem(plan, model_factory=model_factory())
    other = module.ControlledBaselineSystem(common, model_factory=model_factory())
    assert native.name != other.name and "fixture" in native.name


@pytest.mark.parametrize("kind", ["s0_plan", "s0_common", "s1"])
def test_all_simple_baselines_disable_and_publish_sdk_retries(protocol, monkeypatch, kind):
    monkeypatch.setenv("CHAT_SDK_MAX_RETRIES", "12")
    ready = module.prepare_baseline(protocol, kind, {})
    assert ready.settings.chat_sdk_max_retries == 0
    assert ready.metadata["generator"]["chat_sdk_max_retries"] == 0


@pytest.mark.parametrize(
    "field,value", [("bm25_top_k", True), ("bm25_k1", True), ("bm25_b", float("nan"))]
)
def test_invalid_or_nonfinite_bm25_parameters_are_rejected(protocol, field, value):
    data = protocol.model_dump(mode="json")
    data[field] = value
    with pytest.raises(ValueError):
        module.BaselineProtocol.model_validate(data)


def test_secret_settings_guard_is_never_public(protocol):
    ready = module.prepare_baseline(
        protocol, "s0_common", {"BASELINE_KEY": "secret", "BASELINE_URL": "https://example.invalid"}
    )
    system = module.ControlledBaselineSystem(ready, model_factory=model_factory())
    serialized = json.dumps(ready.metadata) + json.dumps(system.metadata)
    assert ready.settings_guard not in serialized and '"secret"' not in serialized


def test_native_adapter_requires_explicit_credentials_before_any_client_construction(
    protocol, monkeypatch
):
    ready = module.prepare_baseline(protocol, "s0_plan", {})
    monkeypatch.setattr(module, "ChatModelRegistry", lambda *a: pytest.fail("must not construct"))
    with pytest.raises(module.ResourceNotReady, match="baseline_generator_credentials_missing"):
        module.ControlledBaselineSystem(ready)


def test_cannot_silently_substitute_common_model_for_literal_plan_s0(protocol):
    value = protocol.model_dump(mode="json")
    value["plan_s0"]["model"] = "fixture-common"
    with pytest.raises(ValueError, match="qwen-plus"):
        module.BaselineProtocol.model_validate(value)


def test_preparation_does_not_construct_models_or_require_dense_graph_resources(
    protocol, monkeypatch
):
    monkeypatch.setattr(
        module, "ChatModelRegistry", lambda *a: pytest.fail("must not construct models")
    )
    for kind in module.SYSTEMS:
        ready = module.prepare_baseline(protocol, kind, {})
        assert ready.metadata["online_model_availability_verified"] is False
        ready.finish_validation()


def test_s1_uses_common_generator_and_only_answer_used_citations(protocol):
    ready = module.prepare_baseline(protocol, "s1", {})
    calls = []
    system = module.ControlledBaselineSystem(
        ready, model_factory=model_factory("130 [E1] [E99]", calls=calls)
    )
    response = system.answer("Na3V2(PO4)3 capacity?")
    assert response.cited_papers == ["P1", "unresolved:E99"]
    assert response.cost_tokens is None and len(calls) == 1
    assert "130 mAh/g" in calls[0][0].content
    assert system.metadata["generator"]["model"] == "fixture-common"
    assert (
        system.metadata["executions"][0]["retrievals"][0]["selected_chunks"][0]["chunk_id"] == "c1"
    )


def test_empty_s1_retrieval_never_constructs_generator(protocol):
    ready = module.prepare_baseline(protocol, "s1", {})
    system = module.ControlledBaselineSystem(
        ready, model_factory=lambda: pytest.fail("must not construct")
    )
    answer = system.answer("unmatchabletokenxyz")
    assert answer.cost_tokens == 0 and answer.text == "No sufficient evidence."
    assert system.metadata["model_invocations"] == 0


def test_s0_has_no_retrieval_and_sends_only_runner_question_not_reference(protocol):
    ready = module.prepare_baseline(protocol, "s0_common", {})
    calls = []
    system = module.ControlledBaselineSystem(ready, model_factory=model_factory(calls=calls))
    item = BenchmarkItem(id="fixture", category="numeric", question="Capacity?", expected_value=130)
    results = run_benchmark([item], system)
    assert calls[0][0].content == "Capacity?"
    assert results[0].cost_tokens is None and len(results[0].result_sha256) == 64
    assert system.metadata["executions"][0]["retrievals"] == []


def test_observed_usage_is_preserved_in_results_and_trace(protocol):
    ready = module.prepare_baseline(protocol, "s0_plan", {})
    system = module.ControlledBaselineSystem(
        ready,
        model_factory=model_factory(
            usage={"input_tokens": 2, "output_tokens": 3, "total_tokens": 5}
        ),
    )
    assert system.answer("Capacity?").cost_tokens == 5
    assert system.metadata["executions"][0]["total_tokens"] == 5


def test_baseline_usage_sink_records_before_and_after_call(protocol):
    ready = module.prepare_baseline(protocol, "s0_plan", {})
    system = module.ControlledBaselineSystem(
        ready,
        model_factory=model_factory(
            usage={"input_tokens": 2, "output_tokens": 3, "total_tokens": 5}
        ),
    )
    records = []
    system.set_usage_sink(lambda q, n, call: records.append((q, n, call)))
    assert system.answer("Capacity?").cost_tokens == 5
    assert [entry[2]["status"] for entry in records] == ["started", "returned"]
    assert system.metadata["executions"][0]["usage_summary"]["invocations"] == 1


def test_provider_failure_is_retained_and_secrets_are_redacted(protocol):
    def invoke(_):
        raise RuntimeError("credential-secret https://secret.invalid")

    ready = module.prepare_baseline(protocol, "s0_plan", {})
    system = module.ControlledBaselineSystem(
        ready, model_factory=lambda: SimpleNamespace(invoke=invoke)
    )
    item = BenchmarkItem(id="fixture", category="numeric", question="Capacity?", expected_value=130)
    results = run_benchmark([item, item.model_copy(update={"id": "second"})], system)
    assert len(results) == 2 and all(r.error for r in results)
    assert "credential-secret" not in str(results) + json.dumps(system.metadata)
    assert system.metadata["model_invocations"] == 2


def test_persistence_failure_prevents_all_further_calls_and_final_scores(protocol):
    ready = module.prepare_baseline(protocol, "s0_common", {})
    calls = []
    system = module.ControlledBaselineSystem(ready, model_factory=model_factory(calls=calls))

    def broken_sink(*args):
        raise OSError("disk unavailable")

    system.set_trace_sink(broken_sink)
    for _ in range(2):
        with pytest.raises(module.SystemOperationalError):
            system.answer("Capacity?")
    assert len(calls) == 1
    with pytest.raises(module.SystemOperationalError):
        system.finish_validation()


def test_changed_source_before_question_stops_generation(protocol, tmp_path):
    ready = module.prepare_baseline(protocol, "s1", {})
    system = module.ControlledBaselineSystem(
        ready, model_factory=lambda: pytest.fail("must not construct")
    )
    (tmp_path / "source.txt").write_text("changed")
    with pytest.raises(module.SystemOperationalError):
        system.answer("capacity")


def test_changed_source_during_call_preserves_raw_response_but_rejects_scoring(protocol, tmp_path):
    ready = module.prepare_baseline(protocol, "s1", {})

    def invoke(_):
        (tmp_path / "source.txt").write_text("changed")
        return AIMessage(content="130 [E1]")

    system = module.ControlledBaselineSystem(
        ready, model_factory=lambda: SimpleNamespace(invoke=invoke)
    )
    with pytest.raises(module.SystemOperationalError):
        system.answer("capacity")
    trace = system.metadata["executions"][0]
    assert trace["generations"][0]["raw_response_not_yet_scored"] == "130 [E1]"
    assert (
        trace["generations"][0]["status"] == "returned" and trace["status"] == "operational_error"
    )
    with pytest.raises(module.SystemOperationalError):
        system.finish_validation()


def test_final_content_check_rejects_same_size_same_mtime_source_tampering(protocol, tmp_path):
    ready = module.prepare_baseline(protocol, "s1", {})
    path = tmp_path / "source.txt"
    before = path.stat()
    path.write_bytes(b"X" * before.st_size)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    ready.check()
    with pytest.raises(module.SystemOperationalError, match="baseline_content_changed"):
        ready.finish_validation()


def test_configuration_drift_stops_generation(protocol):
    ready = module.prepare_baseline(protocol, "s0_common", {})
    ready.settings.chat_primary_model = "changed"
    with pytest.raises(module.SystemOperationalError):
        module.ControlledBaselineSystem(ready, model_factory=model_factory())


def write_protocol(protocol, tmp_path):
    path = tmp_path / "baseline.json"
    path.write_text(protocol.model_dump_json())
    return path


def test_cli_default_is_local_check_only_and_manifest_excludes_credentials(
    protocol, tmp_path, monkeypatch
):
    path = write_protocol(protocol, tmp_path)
    monkeypatch.setenv("BASELINE_KEY", "credential-secret")
    monkeypatch.setenv("BASELINE_URL", "https://example.invalid/v1")
    monkeypatch.setattr(cli, "ControlledBaselineSystem", lambda *a: pytest.fail("no model system"))
    out = tmp_path / "check"
    assert cli.main(["--protocol", str(path), "--system", "s1", "--out-dir", str(out)]) == 0
    manifest = json.loads((out / "run_manifest.json").read_text())
    assert manifest["status"] == "local_inputs_verified_generation_not_started"
    assert manifest["model_invocations"] == 0 and manifest["review"] is None
    assert "credential-secret" not in json.dumps(manifest)
    assert not list(out.glob("*.jsonl"))


@pytest.mark.parametrize("extra", [["--run-with-model-calls"], ["--limit", "-1"]])
def test_invalid_cli_run_does_not_prepare_resources(protocol, tmp_path, monkeypatch, extra):
    path = write_protocol(protocol, tmp_path)
    monkeypatch.setattr(cli, "prepare_baseline", lambda *a: pytest.fail("no preparation"))
    with pytest.raises(SystemExit):
        cli.main(
            [
                "--protocol",
                str(path),
                "--system",
                "s0_plan",
                "--out-dir",
                str(tmp_path / "out"),
                *extra,
            ]
        )


def test_fixture_cli_execution_persists_every_question_and_scored_binding(
    protocol, tmp_path, monkeypatch
):
    path = write_protocol(protocol, tmp_path)
    benchmark = tmp_path / "benchmark.jsonl"
    benchmark.write_text(
        BenchmarkItem(
            id="fixture", split="dev", category="numeric", question="Capacity?", expected_value=130
        ).model_dump_json()
        + "\n"
    )
    review = tmp_path / "synthetic-review.json"
    review.write_text(
        json.dumps(
            {
                "schema": "qa_benchmark_review_signoff_v1",
                "human_review_completed": True,
                "benchmark_sha256": file_sha(benchmark),
                "reviewer": "synthetic-test-only",
                "reviewed_at": "2020-01-01T00:00:00+00:00",
            }
        )
    )
    monkeypatch.setattr(
        cli,
        "ControlledBaselineSystem",
        lambda ready: module.ControlledBaselineSystem(ready, model_factory=model_factory()),
    )
    out = tmp_path / "run"
    assert (
        cli.main(
            [
                "--protocol",
                str(path),
                "--system",
                "s0_common",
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
    assert manifest["status"] == "completed" and manifest["model_invocations"] == 1
    assert "fixture" in manifest["system_name"]
    assert "traces/0001.json" in manifest["artifacts_sha256"]
    result = json.loads(next(out.glob("*.jsonl")).read_text())
    assert (
        result["correct"] is True
        and result["cost_tokens"] is None
        and len(result["result_sha256"]) == 64
    )
