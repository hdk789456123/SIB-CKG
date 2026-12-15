from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langchain_openai import ChatOpenAI

from backend.infrastructure.ai.model_usage import (
    UsagePersistenceError,
    capture_model_usage,
    invoke_observed,
    invoke_structured_observed,
    stream_observed,
)
from backend.infrastructure.eval.usage_io import (
    UsageEventStore,
    reconcile_usage_directory,
    summarize_execution_usage,
)
from backend.infrastructure.ingestion.llm_extraction.client import (
    OpenAICompatibleBackend,
    call_json,
)
from backend.infrastructure.research.planning import PlanSchema
from backend.infrastructure.tools.graph_tool import run_sync
from backend.infrastructure.tools.text2cypher import Text2Cypher
from scripts.summarize_model_usage import main as summarize_main


def response(total=5):
    return AIMessage(
        content="synthetic",
        usage_metadata={"input_tokens": 2, "output_tokens": total - 2, "total_tokens": total},
    )


def test_observation_disabled_preserves_return_object_and_legacy_structured_interface():
    answer = response()
    model = SimpleNamespace(invoke=lambda _: answer)
    assert invoke_observed(model, "question", component="fixture") is answer
    structured = SimpleNamespace(
        with_structured_output=lambda schema: SimpleNamespace(invoke=lambda _: "parsed")
    )
    assert invoke_structured_observed(structured, PlanSchema, [], component="planner") == "parsed"


def test_streamed_usage_chunks_are_aggregated_without_changing_yielded_chunks():
    chunks = [
        AIMessageChunk(content="first"),
        AIMessageChunk(
            content="last",
            usage_metadata={"input_tokens": 2, "output_tokens": 3, "total_tokens": 5},
        ),
    ]
    model = SimpleNamespace(stream=lambda _: iter(chunks))
    with capture_model_usage() as ledger:
        yielded = list(stream_observed(model, "q", component="answer_stream"))
    assert yielded == chunks and all(a is b for a, b in zip(yielded, chunks, strict=True))
    assert ledger.summary()["invocations"] == 1 and ledger.summary()["total_tokens"] == 5


def test_partial_stream_failure_and_invoke_fallback_are_two_requests_with_unknown_total():
    from backend.infrastructure.research.answering import AnswerService

    def stream(_):
        yield AIMessageChunk(content="partial")
        raise RuntimeError("stream disconnected")

    model = SimpleNamespace(stream=stream, invoke=lambda _: response())
    service = AnswerService(None)
    with capture_model_usage() as ledger:
        text = service._generate_text(
            model, prompt_messages=[HumanMessage(content="q")], on_token=lambda text: None
        )
    assert text == "synthetic"
    assert [c["transport"] for c in ledger.calls] == ["langchain_stream", "langchain_invoke"]
    assert ledger.summary()["invocations"] == 2
    assert ledger.summary()["known_total_tokens"] == 5 and ledger.summary()["total_tokens"] is None


def test_stream_without_usage_or_with_nonstandard_chunks_stays_unknown():
    for chunks in ([AIMessageChunk(content="answer")], [SimpleNamespace(content="answer")]):
        with capture_model_usage() as ledger:
            list(
                stream_observed(
                    SimpleNamespace(stream=lambda _, chunks=chunks: iter(chunks)),
                    "q",
                    component="answer_stream",
                )
            )
        assert ledger.summary()["total_tokens"] is None


def test_actual_langchain_streaming_sse_usage_is_captured_without_network():
    events = [
        {
            "id": "s",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "fixture",
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant", "content": "answer"},
                    "finish_reason": None,
                }
            ],
        },
        {
            "id": "s",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "fixture",
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
        },
        {
            "id": "s",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "fixture",
            "choices": [],
            "usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5},
        },
    ]
    body = "".join("data: " + json.dumps(event) + "\n\n" for event in events) + "data: [DONE]\n\n"
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200, headers={"content-type": "text/event-stream"}, text=body
            )
        )
    ) as client:
        model = ChatOpenAI(
            model="fixture",
            api_key="fixture",
            base_url="https://fixture.invalid/v1",
            http_client=client,
            stream_usage=True,
            max_retries=0,
        )
        with capture_model_usage() as ledger:
            chunks = list(
                stream_observed(model, [HumanMessage(content="q")], component="answer_stream")
            )
    assert "".join(c.content for c in chunks) == "answer"
    assert ledger.summary()["total_tokens"] == 5


def test_start_is_durable_before_invoke_and_terminal_record_has_no_raw_prompts(tmp_path):
    store = UsageEventStore(tmp_path / "usage")

    def invoke(_):
        snapshot = json.loads((store.directory / "q0001/c0001.json").read_bytes())
        assert snapshot["status"] == "started" and snapshot["total_tokens"] is None
        return response()

    with capture_model_usage(lambda pos, call: store(1, pos, call)) as ledger:
        invoke_observed(SimpleNamespace(invoke=invoke), "private question", component="answer")
    saved = json.loads((store.directory / "q0001/c0001.json").read_bytes())
    assert saved["status"] == "returned" and saved["total_tokens"] == 5
    assert "private question" not in json.dumps(saved)
    assert store.reconcile()["total_tokens"] == ledger.summary()["total_tokens"] == 5


def test_provider_failure_has_unknown_usage_and_never_serializes_secret_error_text():
    def fail(_):
        raise RuntimeError("credential-secret https://secret.invalid")

    with capture_model_usage() as ledger, pytest.raises(RuntimeError):
        invoke_observed(SimpleNamespace(invoke=fail), "question", component="answer")
    assert ledger.summary()["total_tokens"] is None
    assert ledger.summary()["failed_or_pending"] == 1
    assert "credential-secret" not in json.dumps(ledger.calls)


def test_missing_or_inconsistent_usage_does_not_make_an_apparent_zero_total():
    outputs = [
        response(),
        SimpleNamespace(usage_metadata={"total_tokens": 9, "input_tokens": 4, "output_tokens": 6}),
    ]
    with capture_model_usage() as ledger:
        for reply in outputs:
            invoke_observed(
                SimpleNamespace(invoke=lambda _, reply=reply: reply), "question", component="answer"
            )
    assert ledger.summary()["known_total_tokens"] == 5
    assert ledger.summary()["unknown_usage_n"] == 1 and ledger.summary()["total_tokens"] is None


def test_structured_parsing_failure_still_records_returned_tokens():
    model = SimpleNamespace(
        with_structured_output=lambda *a, **k: SimpleNamespace(
            invoke=lambda _: {
                "raw": response(),
                "parsed": None,
                "parsing_error": ValueError("bad JSON"),
            }
        )
    )
    with capture_model_usage() as ledger, pytest.raises(ValueError):
        invoke_structured_observed(model, PlanSchema, [], component="planner")
    assert ledger.summary()["known_total_tokens"] == ledger.summary()["total_tokens"] == 5
    assert ledger.calls[0]["status"] == "failed"


def test_actual_langchain_openai_structured_transport_preserves_raw_usage_with_no_network():
    requests = []
    plan = {
        "task_type": "fact_qa",
        "sub_tasks": [],
        "retrieval_focus": ["text"],
        "expected_output_format": "answer",
        "entities": [],
    }

    def handle(request):
        payload = json.loads(request.content)
        requests.append(payload)
        message = {"role": "assistant", "content": json.dumps(plan)}
        finish = "stop"
        if payload.get("tools"):
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "fixture-call",
                        "type": "function",
                        "function": {"name": "PlanSchema", "arguments": json.dumps(plan)},
                    }
                ],
            }
            finish = "tool_calls"
        return httpx.Response(
            200,
            json={
                "id": "fixture-response",
                "object": "chat.completion",
                "created": 1,
                "model": "fixture-model",
                "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        model = ChatOpenAI(
            model="fixture-model",
            api_key="fixture-key",
            base_url="https://fixture.invalid/v1",
            http_client=client,
            max_retries=0,
        )
        with capture_model_usage() as ledger:
            parsed = invoke_structured_observed(
                model, PlanSchema, [HumanMessage(content="Plan a query.")], component="planner"
            )
    assert isinstance(parsed, PlanSchema) and parsed.retrieval_focus == ["text"]
    assert len(requests) == 1 and ledger.summary()["total_tokens"] == 10


def test_start_write_failure_prevents_even_the_first_sdk_call():
    calls = []

    def sink(*args):
        raise OSError("disk unavailable")

    with capture_model_usage(sink) as ledger:
        for _ in range(2):
            with pytest.raises(UsagePersistenceError):
                invoke_observed(
                    SimpleNamespace(invoke=lambda x: calls.append(x)), "q", component="answer"
                )
    assert calls == [] and ledger.summary()["invocations"] == 0
    assert ledger.summary()["blocked_before_invoke"] == 1


def test_terminal_write_failure_leaves_pending_disk_record_and_stops_next_call(tmp_path):
    store = UsageEventStore(tmp_path / "usage")
    calls = []

    def sink(pos, call):
        if call["status"] != "started":
            raise OSError("disk unavailable")
        store(1, pos, call)

    def invoke(_):
        calls.append(1)
        return response()

    with capture_model_usage(sink) as ledger:
        for _ in range(2):
            with pytest.raises(UsagePersistenceError):
                invoke_observed(SimpleNamespace(invoke=invoke), "q", component="answer")
    assert calls == [1] and ledger.summary()["total_tokens"] is None
    assert store.reconcile()["unknown_usage_n"] == 1 and store.reconcile()["total_tokens"] is None


def test_event_store_rejects_repeated_terminal_writes_or_changed_call_identity(tmp_path):
    store = UsageEventStore(tmp_path / "usage")
    with capture_model_usage(lambda pos, call: store(1, pos, call)) as ledger:
        invoke_observed(SimpleNamespace(invoke=lambda _: response()), "q", component="answer")
    with pytest.raises(ValueError):
        store(1, 1, ledger.calls[0])
    changed = deepcopy(ledger.calls[0])
    changed["messages_sha256"] = "a" * 64
    with pytest.raises(ValueError):
        store(1, 1, changed)


def test_end_inventory_check_rejects_deleted_or_tampered_call_files(tmp_path):
    store = UsageEventStore(tmp_path / "usage")
    with capture_model_usage(lambda pos, call: store(1, pos, call)) as ledger:
        invoke_observed(SimpleNamespace(invoke=lambda _: response()), "q", component="answer")
    executions = [{"model_calls": ledger.calls}]
    store.verify(executions)
    path = store.directory / "q0001/c0001.json"
    raw = path.read_bytes()
    path.unlink()
    with pytest.raises(ValueError):
        store.verify(executions)
    altered = json.loads(raw)
    altered.update(input_tokens=1, output_tokens=1, total_tokens=2)
    path.write_text(json.dumps(altered))
    with pytest.raises(ValueError, match="differs"):
        store.verify(executions)


def test_existing_pending_records_can_be_reconciled_after_a_restart_without_mutation(
    tmp_path, capsys
):
    store = UsageEventStore(tmp_path / "model_usage")
    with capture_model_usage(lambda pos, call: store(1, pos, call)):
        invoke_observed(SimpleNamespace(invoke=lambda _: response()), "q", component="answer")
    original = (store.directory / "q0001/c0001.json").read_bytes()
    pending = json.loads(original)
    pending.update(status="started", input_tokens=None, output_tokens=None, total_tokens=None)
    pending.pop("finished_unix")
    pending.pop("error_type")
    path = store.directory / "q0001/c0002.json"
    pending["position"] = 2
    path.write_text(json.dumps(pending))
    before = {p: p.read_bytes() for p in store.directory.rglob("*.json")}
    result = reconcile_usage_directory(store.directory)
    assert result["invocations"] == 2 and result["known_total_tokens"] == 5
    assert result["total_tokens"] is None and result["failed_or_pending"] == 1
    assert summarize_main(["--run-dir", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["unknown_usage_n"] == 1
    assert before == {p: p.read_bytes() for p in store.directory.rglob("*.json")}


def test_absent_ledger_and_malformed_usage_are_not_reported_as_zero_cost(tmp_path):
    with pytest.raises(FileNotFoundError):
        reconcile_usage_directory(tmp_path / "missing")
    store = UsageEventStore(tmp_path / "usage")
    with capture_model_usage(lambda pos, call: store(1, pos, call)):
        invoke_observed(SimpleNamespace(invoke=lambda _: response()), "q", component="answer")
    path = store.directory / "q0001/c0001.json"
    bad = json.loads(path.read_bytes())
    bad["total_tokens"] = True
    path.write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="token"):
        store.reconcile()


def test_nested_ledgers_cannot_hide_calls_from_outer_run():
    with capture_model_usage(), pytest.raises(RuntimeError, match="nested"), capture_model_usage():
        pass


def test_guard_failure_does_not_invoke_or_count_as_provider_request():
    def guard():
        raise RuntimeError("inputs changed")

    with capture_model_usage(guard=guard) as ledger, pytest.raises(RuntimeError):
        invoke_observed(
            SimpleNamespace(invoke=lambda _: pytest.fail("must not invoke")),
            "q",
            component="answer",
        )
    assert ledger.summary()["invocations"] == 0


def test_context_propagates_through_actual_graph_async_thread_bridge():
    async def inside():
        return invoke_observed(
            SimpleNamespace(invoke=lambda _: response()), "q", component="text2cypher_fixture"
        )

    async def outer():
        with capture_model_usage() as ledger:
            run_sync(inside())
        return ledger

    ledger = asyncio.run(outer())
    assert ledger.summary()["invocations"] == 1 and ledger.summary()["total_tokens"] == 5


def test_execution_aggregate_keeps_failed_unknown_calls_and_missing_ledgers_explicit():
    with capture_model_usage() as known:
        invoke_observed(SimpleNamespace(invoke=lambda _: response()), "q", component="answer")
    good = {"model_calls": known.calls, "usage_summary": known.summary()}
    summary = summarize_execution_usage([good, {"status": "legacy_without_ledger"}])
    assert summary["known_total_tokens"] == 5 and summary["total_tokens"] is None
    assert summary["all_execution_ledgers_present"] is False


def backend(replies):
    obj = OpenAICompatibleBackend.__new__(OpenAICompatibleBackend)
    obj._settings = SimpleNamespace(
        disable_thinking=False, model="fixture-model", temperature=0.1, max_output_tokens=100
    )
    obj._usage_component = "text2cypher"
    obj._client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock(side_effect=replies)))
    )
    return obj


def raw_reply(content, *, usage=True):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason="stop")],
        usage=SimpleNamespace(prompt_tokens=2, completion_tokens=3, total_tokens=5)
        if usage
        else None,
    )


def test_direct_openai_client_missing_usage_remains_unknown_despite_legacy_zero_defaults():
    obj = backend([raw_reply("{}", usage=False)])
    with capture_model_usage() as ledger:
        _, legacy = asyncio.run(obj.complete([{"role": "user", "content": "q"}]))
    assert legacy["prompt_tokens"] == 0  # Old extraction interface intentionally preserved.
    assert ledger.summary()["total_tokens"] is None and ledger.summary()["unknown_usage_n"] == 1


def test_json_format_reasks_are_individually_counted_before_their_usage_is_discarded():
    obj = backend([raw_reply("not JSON"), raw_reply('{"cypher": null}')])
    with capture_model_usage() as ledger:
        result = asyncio.run(call_json(obj, "system", "question", base_delay_s=0))
    assert result[0] == {"cypher": None}
    assert ledger.summary()["invocations"] == 2 and ledger.summary()["total_tokens"] == 10


def test_transport_retry_is_recorded_with_unknown_failed_request_usage():
    obj = backend([RuntimeError("fixture transport failure"), raw_reply('{"cypher": null}')])
    with capture_model_usage() as ledger:
        asyncio.run(call_json(obj, "system", "question", base_delay_s=0))
    assert ledger.summary()["invocations"] == 2
    assert ledger.summary()["known_total_tokens"] == 5 and ledger.summary()["total_tokens"] is None
    assert [c["status"] for c in ledger.calls] == ["failed", "returned"]


def test_usage_persistence_failure_bypasses_json_client_retry_and_sleep(monkeypatch):
    obj = backend([raw_reply("{}")])

    def bad_sink(*args):
        raise OSError("disk unavailable")

    monkeypatch.setattr(asyncio, "sleep", AsyncMock(side_effect=AssertionError("must not retry")))
    with capture_model_usage(bad_sink), pytest.raises(UsagePersistenceError):
        asyncio.run(call_json(obj, "system", "question"))
    assert obj._client.chat.completions.create.await_count == 0


def test_actual_text2cypher_guard_repair_makes_two_independently_observed_requests():
    obj = backend(
        [
            raw_reply('{"cypher": "CREATE (n:Material) RETURN n"}'),
            raw_reply('{"cypher": "MATCH (m:Material) RETURN m LIMIT 1"}'),
        ]
    )
    tool = Text2Cypher(
        obj, SimpleNamespace(read=lambda q: [{"material": "fixture"}]), max_repairs=1
    )
    with capture_model_usage() as ledger:
        result = asyncio.run(tool.run("Find a material."))
    assert result.status == "ok" and result.attempts == 2
    assert ledger.summary()["invocations"] == 2 and ledger.summary()["total_tokens"] == 10
    assert {c["component"] for c in ledger.calls} == {"text2cypher"}


def test_native_reflection_and_query_rewrite_are_separate_recorded_calls():
    from langchain_core.documents import Document

    from backend.infrastructure.research.verification import RegistrySelfRAGAdapter
    from backend.workflows.research.nodes.rewrite import LLMQueryRewriter

    model = SimpleNamespace(invoke=lambda _: response())
    adapter = RegistrySelfRAGAdapter(
        SimpleNamespace(is_configured=lambda role: True, get=lambda role: model)
    )
    with capture_model_usage() as ledger:
        adapter.reflect(query="q", answer="answer", documents=[Document(page_content="evidence")])
        LLMQueryRewriter(model).rewrite(query="q", previous_queries=[])
    assert [call["component"] for call in ledger.calls] == ["self_reflection", "query_rewrite"]
    assert ledger.summary()["total_tokens"] == 10


def test_hyde_is_recorded_once_and_numeric_skip_remains_zero(monkeypatch):
    from backend.infrastructure.retrieval import hyde

    settings = SimpleNamespace(
        hyde_enabled=True,
        hyde_provider="openai",
        chat_primary_provider="openai",
        hyde_model="fixture-hyde",
        chat_primary_model="fixture-main",
        openai_api_key="fixture",
        openai_base_url="https://fixture.invalid",
    )
    monkeypatch.setattr(
        hyde, "init_chat_model", lambda *a, **k: SimpleNamespace(invoke=lambda _: response())
    )
    with capture_model_usage() as ledger:
        assert hyde.expand_query_with_hyde("Explain crystal stability.", settings) == "synthetic"
        hyde.expand_query_with_hyde("Which materials exceed 150 mAh/g at 1C?", settings)
    assert ledger.summary()["invocations"] == 1 and ledger.calls[0]["model"] == "fixture-hyde"


@pytest.mark.parametrize('usage,expected', [
    ({'prompt_tokens': 2, 'completion_tokens': 3, 'total_tokens': 5}, 5),
    (None, None),
    ({'prompt_tokens': 2, 'completion_tokens': 3, 'total_tokens': 8}, None),
])
def test_length_exception_keeps_actual_usage_without_claiming_success(usage, expected):
    from openai import LengthFinishReasonError
    from openai.types.chat import ChatCompletion
    completion = ChatCompletion.model_validate({
        'id': 'fixture', 'object': 'chat.completion', 'created': 1, 'model': 'fixture',
        'choices': [{'index': 0, 'finish_reason': 'length', 'message': {'role': 'assistant', 'content': 'cut'}}],
        'usage': usage,
    })
    def fail(_):
        raise LengthFinishReasonError(completion=completion)
    with capture_model_usage() as ledger, pytest.raises(LengthFinishReasonError):
        invoke_observed(SimpleNamespace(invoke=fail), 'q', component='planner')
    assert ledger.calls[0]['status'] == 'failed'
    assert ledger.calls[0]['total_tokens'] == expected
    assert ledger.calls[0]['finish_reason'] == 'length'
    assert ledger.calls[0]['output_text_chars'] == 3
