"""Atomic lifecycle snapshots for controlled model calls; pending calls stay unknown."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from backend.infrastructure.ai.model_usage import UsageLedger
from backend.infrastructure.retrieval.bound_hybrid_index import write_json


def _validate_call(call, position):
    if (
        not isinstance(call, dict)
        or call.get("position") != position
        or type(call.get("position")) is not int
    ):
        raise ValueError("invalid usage call position")
    if call.get("status") not in {"started", "returned", "failed"}:
        raise ValueError("invalid usage call status")
    if not isinstance(call.get("component"), str) or not call["component"]:
        raise ValueError("usage component missing")
    if not isinstance(call.get("messages_sha256"), str) or not re.fullmatch(
        r"[0-9a-f]{64}", call["messages_sha256"]
    ):
        raise ValueError("invalid usage input SHA")
    if type(call.get("started_unix")) not in (int, float) or not math.isfinite(
        call["started_unix"]
    ):
        raise ValueError("invalid usage timestamp")
    for name in ("input_tokens", "output_tokens", "total_tokens"):
        value = call.get(name)
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("invalid observed token count")
    if (
        all(call.get(k) is not None for k in ("input_tokens", "output_tokens", "total_tokens"))
        and call["input_tokens"] + call["output_tokens"] != call["total_tokens"]
    ):
        raise ValueError("inconsistent observed token count")
    if call["status"] == "started" and any(
        call.get(k) is not None for k in ("input_tokens", "output_tokens", "total_tokens")
    ):
        raise ValueError("pending call cannot claim observed usage")


def reconcile_usage_directory(directory: Path):
    """Read existing durable records without creating files, reconstructing known subtotals."""
    if not directory.is_dir():
        raise FileNotFoundError("usage directory missing; no ledger is not evidence of zero calls")
    ledger = UsageLedger()
    by_question, by_component = {}, {}
    for folder in sorted(directory.iterdir()):
        if not folder.is_dir() or not re.fullmatch(r"q\d{4,}", folder.name):
            raise ValueError("unexpected usage inventory entry")
        calls = []
        for position, path in enumerate(sorted(folder.iterdir()), 1):
            if not path.is_file() or path.name != f"c{position:04d}.json":
                raise ValueError("model call inventory has missing or unexpected entries")
            call = json.loads(path.read_bytes())
            _validate_call(call, position)
            calls.append(call)
            by_component.setdefault(call["component"], UsageLedger()).calls.append(call)
        if not calls:
            raise ValueError("empty question usage directory")
        group = UsageLedger()
        group.calls = calls
        by_question[folder.name] = group.summary()
        ledger.calls.extend(calls)
    return {
        **ledger.summary(),
        "by_question": by_question,
        "by_component": {name: group.summary() for name, group in by_component.items()},
        "scope": "persisted instrumented logical invocations; missing ledgers and hidden HTTP retries are not recovered",
    }


class UsageEventStore:
    def __init__(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=False)
        self.directory = directory

    def __call__(self, question, position, call):
        if type(question) is not int or question < 1 or type(position) is not int or position < 1:
            raise ValueError("positive question and call positions required")
        if call["position"] != position:
            raise ValueError("usage position mismatch")
        _validate_call(call, position)
        target = self.directory / f"q{question:04d}" / f"c{position:04d}.json"
        target.parent.mkdir(exist_ok=True)
        if target.exists():
            previous = json.loads(target.read_bytes())
            if previous.get("status") != "started" or call["status"] not in {"returned", "failed"}:
                raise ValueError("only a pending model call can receive a terminal snapshot")
            keys = (
                "position",
                "component",
                "model",
                "transport",
                "messages_sha256",
                "started_unix",
            )
            if any(previous[key] != call[key] for key in keys):
                raise ValueError("usage call identity changed")
        elif call["status"] != "started":
            raise ValueError("a model call start must be persisted first")
        write_json(target, call)

    def reconcile(self):
        return reconcile_usage_directory(self.directory)

    def verify(self, executions):
        expected = {}
        for question, trace in enumerate(executions, 1):
            if "model_calls" not in trace:
                raise ValueError("execution missing model-call inventory")
            for position, call in enumerate(trace["model_calls"], 1):
                _validate_call(call, position)
                expected[self.directory / f"q{question:04d}" / f"c{position:04d}.json"] = call
        self.reconcile()
        actual = {path for path in self.directory.rglob("*") if path.is_file()}
        if actual != set(expected):
            raise ValueError("durable usage inventory differs from execution ledger")
        if any(json.loads(path.read_bytes()) != call for path, call in expected.items()):
            raise ValueError("durable usage call differs from execution ledger")


def summarize_execution_usage(executions):
    ledger = UsageLedger()
    coverage_complete = all(
        "usage_summary" in trace and "model_calls" in trace for trace in executions
    )
    for trace in executions:
        ledger.calls.extend(trace.get("model_calls", []))
        ledger.persistence_failed |= trace.get("usage_summary", {}).get("persistence_failed", False)
    summary = ledger.summary()
    summary["all_execution_ledgers_present"] = coverage_complete
    if not coverage_complete:
        summary.update(total_tokens=None, all_returned_usage_observed=False)
    return summary
