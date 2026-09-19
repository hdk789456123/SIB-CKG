from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any


@dataclass
class EvalRuntimeState:
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _status: str = "idle"
    _report: dict[str, Any] | None = None
    _error: str = ""

    def try_start(self) -> bool:
        with self._lock:
            if self._status == "running":
                return False
            self._status = "running"
            self._report = None
            self._error = ""
            return True

    def finish(self, *, report: dict[str, Any]) -> None:
        with self._lock:
            self._report = report
            self._status = "done"
            self._error = ""

    def fail(self, *, error: str) -> None:
        with self._lock:
            self._status = "error"
            self._report = None
            self._error = error

    def status(self) -> dict[str, str]:
        with self._lock:
            return {"status": self._status, "error": self._error}

    def report(self) -> dict[str, Any] | None:
        with self._lock:
            return self._report
