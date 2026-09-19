from __future__ import annotations

from collections.abc import Callable
from time import sleep
from typing import TypeVar

T = TypeVar("T")


def with_retry(fn: Callable[[], T], *, attempts: int = 2, delay_s: float = 0.0) -> T:
    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            return fn()
        except Exception as exc:  # pragma: no cover
            last_error = exc
            if delay_s:
                sleep(delay_s)
    assert last_error is not None
    raise last_error
