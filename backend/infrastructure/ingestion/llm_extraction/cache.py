"""Content-addressed response cache (plan v2, ADR-8).

Key = sha256(model | prompt_version | system prompt | user prompt). Re-running an
extraction with the same inputs costs nothing and returns byte-identical results, which
is what makes ``make reproduce`` possible without API spend.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


def cache_key(*parts: str) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\x1f")
    return digest.hexdigest()


class ResponseCache:
    def __init__(self, path: str | Path, *, read_only: bool = False) -> None:
        self._path = Path(path)
        self._read_only = read_only
        self._lock = threading.Lock()
        if read_only:
            self._connection = sqlite3.connect(
                self._path.resolve().as_uri() + "?mode=ro", uri=True, check_same_thread=False
            )
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(str(self._path), check_same_thread=False)
        self._connection.execute(
            "CREATE TABLE IF NOT EXISTS responses ("
            " key TEXT PRIMARY KEY, model TEXT, prompt_version TEXT,"
            " content TEXT NOT NULL, usage TEXT, created_at REAL)"
        )
        self._connection.commit()

    def get(self, key: str) -> tuple[str, dict[str, Any]] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT content, usage FROM responses WHERE key = ?", (key,)
            ).fetchone()
        if row is None:
            return None
        return row[0], json.loads(row[1] or "{}")

    def put(
        self, key: str, content: str, usage: dict[str, Any], *, model: str, prompt_version: str
    ) -> None:
        if self._read_only:
            raise RuntimeError("cannot write to a read-only response cache")
        with self._lock:
            self._connection.execute(
                "INSERT OR REPLACE INTO responses VALUES (?, ?, ?, ?, ?, ?)",
                (key, model, prompt_version, content, json.dumps(usage), time.time()),
            )
            self._connection.commit()

    def close(self) -> None:
        with self._lock:
            self._connection.close()
