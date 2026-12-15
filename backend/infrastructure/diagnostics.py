"""Opt-in execution diagnostics; ordinary application fallback behavior is unchanged."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

_ACTIVE: ContextVar[list[dict] | None] = ContextVar("execution_degradations", default=None)


def report_degradation(component: str, code: str, error: BaseException | None = None) -> None:
    sink = _ACTIVE.get()
    if sink is None:
        return
    if len(sink) >= 256:
        if len(sink) == 256:
            sink.append(
                {"component": "diagnostics", "code": "event_limit_exceeded", "error_type": None}
            )
        return
    # No exception messages, credentials, endpoints, prompts or source text are stored.
    sink.append(
        {
            "component": component,
            "code": code,
            "error_type": type(error).__name__ if error else None,
        }
    )


@contextmanager
def capture_degradations():
    events: list[dict] = []
    token = _ACTIVE.set(events)
    try:
        yield events
    finally:
        _ACTIVE.reset(token)
