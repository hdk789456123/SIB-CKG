from __future__ import annotations

import importlib.util
import json
import socket

import httpx
import pytest
from langchain_core.messages import HumanMessage
from openai import APIConnectionError, InternalServerError, RateLimitError
from pydantic import ValidationError

from backend.config.settings import AppSettings
from backend.infrastructure.ai import chat_models
from backend.infrastructure.ai.chat_models import ChatModelRegistry, ChatRole
from backend.infrastructure.ai.model_usage import capture_model_usage, invoke_observed
from backend.infrastructure.eval.usage_io import UsageEventStore
from backend.infrastructure.research.answering import AnswerService
from backend.infrastructure.retrieval import hyde
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: pytest.fail("network forbidden"))
    monkeypatch.delenv("CHAT_SDK_MAX_RETRIES", raising=False)


def settings(**kwargs):
    return AppSettings(
        _env_file=None,
        chat_primary_provider="openai",
        chat_primary_model="fixture-generator",
        chat_fast_provider="openai",
        chat_fast_model="fixture-fast",
        chat_judge_provider="openai",
        chat_judge_model="fixture-judge",
        openai_api_key="fixture",
        openai_base_url="https://fixture.invalid/v1",
        **kwargs,
    )


@pytest.mark.parametrize("value", [True, False, -1, 0.0, 1.5, "bad"])
def test_invalid_retry_settings_are_rejected(value):
    with pytest.raises(ValidationError):
        settings(chat_sdk_max_retries=value)


def test_retry_setting_accepts_environment_integer(monkeypatch):
    monkeypatch.setenv("CHAT_SDK_MAX_RETRIES", "0")
    assert settings().chat_sdk_max_retries == 0


@pytest.mark.parametrize("value", [None, 0, 3])
def test_registry_passes_explicit_retries_to_all_roles_but_leaves_default_unset(value, monkeypatch):
    seen = []
    actual_init = chat_models.init_chat_model

    def init(*args, **kwargs):
        seen.append(kwargs.copy())
        return actual_init(*args, **kwargs)

    monkeypatch.setattr(chat_models, "init_chat_model", init)
    registry = ChatModelRegistry(settings(chat_sdk_max_retries=value))
    for role in ChatRole:
        model = registry.get(role)
        if value is None:
            assert "max_retries" not in seen[-1]
            assert model.max_retries is None
        else:
            assert seen[-1]["max_retries"] == value
            assert model.root_client.max_retries == model.root_async_client.max_retries == value
    assert len(seen) == 3


def test_non_openai_provider_does_not_receive_an_openai_retry_option(monkeypatch):
    seen = {}
    monkeypatch.setattr(chat_models, "init_chat_model", lambda *a, **k: seen.update(k))
    config = settings(chat_sdk_max_retries=0)
    config.chat_primary_provider = "fixture-other-provider"
    ChatModelRegistry(config).get(ChatRole.PRIMARY)
    assert "max_retries" not in seen


@pytest.mark.parametrize("value", [None, 0, 3])
def test_hyde_receives_runtime_retry_setting(value, monkeypatch):
    seen = []
    actual_init = hyde.init_chat_model

    def handle(request):
        seen.append(json.loads(request.content))
        return httpx.Response(500, json={"error": {"message": "synthetic"}})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        def init(*args, **kwargs):
            seen.append(kwargs.copy())
            model = actual_init(*args, http_client=client, **kwargs)
            if value != 0:
                from types import SimpleNamespace

                return SimpleNamespace(invoke=lambda _: "synthetic")
            assert model.root_client.max_retries == 0
            return model

        monkeypatch.setattr(hyde, "init_chat_model", init)
        runtime = RetrievalRuntimeSettings.from_app_settings(
            settings(chat_sdk_max_retries=value, hyde_enabled=True)
        )
        assert runtime.chat_sdk_max_retries == value
        query = "Explain structural stability in sodium cathodes"
        with capture_model_usage() as ledger:
            result = hyde.expand_query_with_hyde(query, runtime)
        if value is None:
            assert "max_retries" not in seen[0]
        else:
            assert seen[0]["max_retries"] == value
        if value == 0:
            assert result == query and len(seen) == 2  # constructor + one HTTP request
            assert ledger.summary()["failed_or_pending"] == 1
            assert ledger.summary()["total_tokens"] is None


def failing_transport(failure, requests):
    def handle(request):
        requests.append(request)
        if failure == "timeout":
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        return httpx.Response(failure, json={"error": {"message": "synthetic"}})

    return httpx.MockTransport(handle)


@pytest.mark.parametrize("failure,error", [(429, RateLimitError), (500, InternalServerError), ("timeout", APIConnectionError)])
def test_actual_sync_sdk_sends_only_one_request_on_retryable_failure(failure, error, monkeypatch):
    requests = []
    actual_init = chat_models.init_chat_model
    with httpx.Client(transport=failing_transport(failure, requests)) as client:
        monkeypatch.setattr(
            chat_models, "init_chat_model",
            lambda *a, **k: actual_init(*a, http_client=client, **k),
        )
        model = ChatModelRegistry(settings(chat_sdk_max_retries=0)).get(ChatRole.PRIMARY)
        with capture_model_usage() as ledger, pytest.raises(error):
            invoke_observed(model, [HumanMessage(content="fixture")], component="generator")
    assert len(requests) == 1
    assert len(ledger.calls) == 1
    assert ledger.summary()["failed_or_pending"] == 1
    assert ledger.summary()["total_tokens"] is None


@pytest.mark.skipif(importlib.util.find_spec("pytest_asyncio") is None, reason="requires pytest-asyncio (project dev extra)")
@pytest.mark.asyncio
@pytest.mark.parametrize("failure,error", [(429, RateLimitError), (500, InternalServerError), ("timeout", APIConnectionError)])
async def test_actual_async_sdk_sends_only_one_request_on_retryable_failure(failure, error, monkeypatch):
    requests = []
    actual_init = chat_models.init_chat_model
    async with httpx.AsyncClient(transport=failing_transport(failure, requests)) as client:
        monkeypatch.setattr(
            chat_models, "init_chat_model",
            lambda *a, **k: actual_init(*a, http_async_client=client, **k),
        )
        model = ChatModelRegistry(settings(chat_sdk_max_retries=0)).get(ChatRole.PRIMARY)
        with pytest.raises(error):
            await model.ainvoke([HumanMessage(content="fixture")])
    assert len(requests) == 1


def test_native_stream_failure_fallback_is_two_durable_calls_with_unknown_total(tmp_path, monkeypatch):
    store = UsageEventStore(tmp_path / "usage")
    requests = []
    actual_init = chat_models.init_chat_model

    def handle(request):
        payload = json.loads(request.content)
        requests.append(payload)
        path = store.directory / f"q0001/c{len(requests):04d}.json"
        assert json.loads(path.read_bytes())["status"] == "started"
        if payload.get("stream"):
            return httpx.Response(500, json={"error": {"message": "synthetic"}})
        return httpx.Response(200, json={
            "id": "fixture", "object": "chat.completion", "created": 1,
            "model": "fixture-generator",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "answer"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5},
        })

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        monkeypatch.setattr(
            chat_models, "init_chat_model",
            lambda *a, **k: actual_init(*a, http_client=client, **k),
        )
        model = ChatModelRegistry(settings(chat_sdk_max_retries=0)).get(ChatRole.PRIMARY)
        with capture_model_usage(lambda pos, call: store(1, pos, call)) as ledger:
            answer = AnswerService(None)._generate_text(
                model, prompt_messages=[HumanMessage(content="fixture")], on_token=lambda _: None
            )
    assert answer == "answer"
    assert [payload.get("stream", False) for payload in requests] == [True, False]
    assert [c["transport"] for c in ledger.calls] == ["langchain_stream", "langchain_invoke"]
    assert ledger.summary()["invocations"] == 2
    assert ledger.summary()["known_total_tokens"] == 5
    assert ledger.summary()["total_tokens"] is None
    assert store.reconcile()["total_tokens"] is None
