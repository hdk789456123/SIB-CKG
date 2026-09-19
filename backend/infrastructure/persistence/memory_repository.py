from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from backend.config.settings import AppSettings
from backend.domain.memory import MemoryRecord
from backend.infrastructure.persistence.mysql import ensure_long_term_memory_table, mysql_connection


class MySQLMemoryRepository:
    def __init__(
        self,
        settings: AppSettings,
        *,
        connection_factory: Callable[[], Any] | None = None,
        ensure_table: Callable[[AppSettings], None] | None = None,
    ) -> None:
        self._settings = settings
        self._connection_factory = connection_factory or (lambda: mysql_connection(settings))
        self._ensure_table = ensure_table or ensure_long_term_memory_table
        self._table_ready = False

    def _ensure_table_initialized(self) -> None:
        if self._table_ready:
            return
        self._ensure_table(self._settings)
        self._table_ready = True

    def list_for_user(self, user_id: str, limit: int) -> list[MemoryRecord]:
        self._ensure_table_initialized()
        safe_limit = max(1, int(limit))
        with self._connection_factory() as conn, conn.cursor() as cursor:
            cursor.execute(
                """
                    SELECT id, user_id, memory_type, content, source_query, importance, created_at
                    FROM sib_long_term_memory
                    WHERE user_id = %s
                    ORDER BY importance DESC, created_at DESC
                    LIMIT %s    
                    """,
                (user_id, safe_limit),
            )
            rows = cursor.fetchall()

        records: list[MemoryRecord] = []
        for row in rows:
            created_at = row[6]
            if isinstance(created_at, datetime):
                created = created_at.isoformat()
            elif created_at is None:
                created = None
            else:
                created = str(created_at)
            records.append(
                MemoryRecord(
                    id=int(row[0]) if row[0] is not None else None,
                    user_id=str(row[1]),
                    memory_type=str(row[2]),
                    content=str(row[3]),
                    source_query="" if row[4] is None else str(row[4]),
                    importance=float(row[5]),
                    created_at=created,
                )
            )
        return records

    def save(self, record: MemoryRecord) -> None:
        self._ensure_table_initialized()
        with self._connection_factory() as conn, conn.cursor() as cursor:
            cursor.execute(
                """
                    INSERT INTO sib_long_term_memory
                        (user_id, memory_type, content, source_query, importance)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                (
                    record.user_id,
                    record.memory_type,
                    record.content,
                    record.source_query,
                    record.importance,
                ),
            )
            self._trim_for_user(cursor, record.user_id)

    def _trim_for_user(self, cursor: Any, user_id: str) -> None:
        max_n = max(1, int(self._settings.memory_max_long_term))
        cursor.execute(
            """
            DELETE FROM sib_long_term_memory
            WHERE user_id = %s
              AND id NOT IN (
                  SELECT id FROM (
                      SELECT id FROM sib_long_term_memory
                      WHERE user_id = %s
                      ORDER BY importance DESC, created_at DESC
                      LIMIT %s
                  ) AS top_n
              )
            """,
            (user_id, user_id, max_n),
        )

    def delete(self, memory_id: int, user_id: str) -> bool:
        self._ensure_table_initialized()
        with self._connection_factory() as conn, conn.cursor() as cursor:
            affected = cursor.execute(
                "DELETE FROM sib_long_term_memory WHERE id = %s AND user_id = %s",
                (memory_id, user_id),
            )
        return affected > 0

    def clear(self, user_id: str) -> int:
        self._ensure_table_initialized()
        with self._connection_factory() as conn, conn.cursor() as cursor:
            return int(
                cursor.execute(
                    "DELETE FROM sib_long_term_memory WHERE user_id = %s",
                    (user_id,),
                )
            )
