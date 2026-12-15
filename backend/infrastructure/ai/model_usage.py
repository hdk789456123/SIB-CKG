"""Opt-in per-invocation usage capture; absence of telemetry never means zero cost."""

from __future__ import annotations

import copy
import hashlib
import json
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from types import SimpleNamespace

from langchain_core.messages import AIMessageChunk, BaseMessage, message_to_dict

_ACTIVE: ContextVar[UsageLedger | None] = ContextVar("model_usage_ledger", default=None)


class UsagePersistenceError(RuntimeError):
    """Required telemetry could not be saved; subsequent invocation must not proceed."""


def _usage(reply):
    usage = getattr(reply, "usage_metadata", None)
    if not isinstance(usage, dict) or not usage:
        metadata = getattr(reply, "response_metadata", None)
        usage = metadata.get("token_usage") if isinstance(metadata, dict) else None
    return usage if isinstance(usage, dict) else None


def _message_sha(messages):
    if isinstance(messages, str):
        value = [{"role": "user", "content": messages}]
    else:
        value = [message_to_dict(m) if isinstance(m, BaseMessage) else m for m in messages]
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    ).hexdigest()


class UsageLedger:
    def __init__(self, sink=None, guard=None):
        self._lock = threading.RLock()
        self.calls = []
        self.sink = sink
        self.guard = guard
        self.persistence_failed = False

    def _save(self, call):
        if self.persistence_failed:
            raise UsagePersistenceError("model_usage_persistence_unavailable")
        if self.sink is not None:
            try:
                self.sink(call["position"], copy.deepcopy(call))
            except Exception:
                self.persistence_failed = True
                raise UsagePersistenceError("model_usage_persistence_unavailable") from None

    def begin(self, component, messages, model, transport):
        with self._lock:
            if self.persistence_failed:
                raise UsagePersistenceError("model_usage_persistence_unavailable")
            if self.guard is not None:
                self.guard()
            call = {
                "position": len(self.calls) + 1,
                "component": component,
                "model": model,
                "transport": transport,
                "status": "started",
                "started_unix": time.time(),
                "messages_sha256": _message_sha(messages),
                "input_tokens": None,
                "output_tokens": None,
                "total_tokens": None,
                "monetary_cost": None,
            }
            self.calls.append(call)
            try:
                self._save(call)  # Durable start precedes the SDK call.
            except UsagePersistenceError:
                call["status"] = "blocked_before_invoke"
                raise
            return call

    def end(self, call, response, error):
        with self._lock:
            total = response_total_tokens(response)
            usage = _usage(response)
            metadata = getattr(response, "response_metadata", {}) or {}
            content = getattr(response, "content", None)
            chars = getattr(response, "output_text_chars", None)
            if chars is None and isinstance(content, str):
                chars = len(content)
            call["output_text_chars"] = chars if type(chars) is int and chars >= 0 else None
            call["finish_reason"] = metadata.get("finish_reason")
            details = (usage or {}).get("output_token_details") or (usage or {}).get("completion_tokens_details") or {}
            reasoning = details.get("reasoning", details.get("reasoning_tokens")) if isinstance(details, dict) else None
            call["reasoning_tokens"] = reasoning if type(reasoning) is int and reasoning >= 0 else None
            chain, cursor = [], error
            while cursor is not None and len(chain) < 8:
                chain.append(type(cursor).__name__)
                cursor = cursor.__cause__ or cursor.__context__
            call["error_chain_types"] = chain
            call["total_tokens"] = total
            if usage is not None and total is not None:
                for target, keys in (
                    ("input_tokens", ("input_tokens", "prompt_tokens")),
                    ("output_tokens", ("output_tokens", "completion_tokens")),
                ):
                    value = next((usage[key] for key in keys if key in usage), None)
                    call[target] = value if type(value) is int and value >= 0 else None
            call.update(
                status="failed" if error else "returned",
                finished_unix=time.time(),
                error_type=type(error).__name__ if error else None,
            )
            self._save(call)

    def summary(self):
        with self._lock:
            started = [c for c in self.calls if c["status"] != "blocked_before_invoke"]
            known = [c["total_tokens"] for c in started if c["total_tokens"] is not None]
            complete = len(known) == len(started) and not self.persistence_failed
            return {
                "invocations": len(started),
                "blocked_before_invoke": len(self.calls) - len(started),
                "returned": sum(c["status"] == "returned" for c in self.calls),
                "failed_or_pending": sum(c["status"] != "returned" for c in started),
                "known_usage_n": len(known),
                "unknown_usage_n": len(started) - len(known),
                "known_total_tokens": sum(known),
                "total_tokens": sum(known) if complete else None,
                "all_returned_usage_observed": complete,
                "monetary_cost": None,
                "underlying_http_requests": None,
                "persistence_failed": self.persistence_failed,
            }


@contextmanager
def capture_model_usage(sink=None, guard=None):
    if _ACTIVE.get() is not None:
        raise RuntimeError("nested usage ledgers would hide calls from the outer execution")
    ledger = UsageLedger(sink, guard)
    token = _ACTIVE.set(ledger)
    try:
        yield ledger
    finally:
        _ACTIVE.reset(token)


@contextmanager
def model_call(component, messages, *, model=None, transport="langchain_invoke"):
    ledger = _ACTIVE.get()
    if ledger is None:
        yield SimpleNamespace(observe=lambda response: None)
        return
    call = ledger.begin(component, messages, model, transport)
    observed = SimpleNamespace(response=None)
    error = None
    try:
        yield SimpleNamespace(observe=lambda response: setattr(observed, "response", response))
    except BaseException as exc:
        error = exc
        # OpenAI raises before returning the raw message on finish_reason=length.
        # Its completion still contains billable usage; keep the failed status.
        if observed.response is None and getattr(exc, "completion", None) is not None:
            observed.response = raw_openai_usage(exc.completion)
        raise
    finally:
        ledger.end(call, observed.response, error)


def invoke_observed(model, messages, *, component, model_name=None):
    with model_call(
        component, messages, model=model_name or getattr(model, "model_name", None)
    ) as call:
        response = model.invoke(messages)
        call.observe(response)
        return response


def stream_observed(model, messages, *, component):
    if _ACTIVE.get() is None:
        yield from model.stream(messages)
        return
    with model_call(
        component, messages, model=getattr(model, "model_name", None), transport="langchain_stream"
    ) as call:
        aggregate = None
        unsupported = False
        chars = 0
        finish_reason = None
        for chunk in model.stream(messages):
            if isinstance(chunk, AIMessageChunk):
                # LangChain chunk addition defines usage metadata as additive deltas.
                # Aggregate only metadata; no generated or reasoning text is retained here.
                observed = AIMessageChunk(content="", usage_metadata=chunk.usage_metadata)
                if isinstance(chunk.content, str):
                    chars += len(chunk.content)
                finish_reason = chunk.response_metadata.get("finish_reason") or finish_reason
                try:
                    aggregate = observed if aggregate is None else aggregate + observed
                except Exception:
                    unsupported = True
            else:
                unsupported = True
            yield chunk
        if not unsupported:
            call.observe(SimpleNamespace(
                usage_metadata=aggregate.usage_metadata if aggregate is not None else None,
                response_metadata={"finish_reason": finish_reason}, output_text_chars=chars,
            ))


def invoke_structured_observed(model, schema, messages, *, component):
    if _ACTIVE.get() is None:
        return model.with_structured_output(schema).invoke(messages)
    runnable = model.with_structured_output(schema, include_raw=True)
    with model_call(component, messages, model=getattr(model, "model_name", None)) as call:
        result = runnable.invoke(messages)
        if not isinstance(result, dict):
            raise ValueError("structured usage capture requires raw/parsed response")
        call.observe(result.get("raw"))
        if result.get("parsing_error") is not None or result.get("parsed") is None:
            raise ValueError("structured generation parsing failed")
        return result["parsed"]


def raw_openai_usage(response):
    usage = getattr(response, "usage", None)
    if isinstance(usage, dict):
        value = usage
    else:
        value = {
            k: getattr(usage, k, None)
            for k in ("prompt_tokens", "completion_tokens", "total_tokens")
        }
    if not isinstance(usage, dict):
        details = getattr(usage, "completion_tokens_details", None)
        if details is not None:
            value["completion_tokens_details"] = {"reasoning_tokens": getattr(details, "reasoning_tokens", None)}
    choices = getattr(response, "choices", [])
    first = choices[0] if choices else None
    content = getattr(getattr(first, "message", None), "content", None)
    return SimpleNamespace(
        response_metadata={"token_usage": value, "finish_reason": getattr(first, "finish_reason", None)},
        content=content,
    )


def response_total_tokens(reply) -> int | None:
    """Return observed usage only; missing or inconsistent provider fields stay unknown."""
    usage = getattr(reply, "usage_metadata", None)
    if not isinstance(usage, dict) or not usage:
        metadata = getattr(reply, "response_metadata", None)
        usage = metadata.get("token_usage") if isinstance(metadata, dict) else None
    if not isinstance(usage, dict):
        return None
    total = usage.get("total_tokens")
    if total is not None:
        if type(total) is not int or total < 0:
            return None
        for input_key, output_key in (
            ("input_tokens", "output_tokens"),
            ("prompt_tokens", "completion_tokens"),
        ):
            if input_key in usage and output_key in usage:
                parts = [usage[input_key], usage[output_key]]
                if (
                    any(type(value) is not int or value < 0 for value in parts)
                    or sum(parts) != total
                ):
                    return None
        return total
    for input_key, output_key in (
        ("input_tokens", "output_tokens"),
        ("prompt_tokens", "completion_tokens"),
    ):
        counts = [usage.get(input_key), usage.get(output_key)]
        if all(type(value) is int and value >= 0 for value in counts):
            return sum(counts)
    return None
