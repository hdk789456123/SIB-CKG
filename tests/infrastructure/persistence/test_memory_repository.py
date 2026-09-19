from __future__ import annotations

from backend.config.settings import AppSettings
from backend.domain.memory import MemoryRecord
from backend.infrastructure.persistence.memory_repository import MySQLMemoryRepository


class FakeCursor:
    def __init__(
        self,
        *,
        rows: list[tuple[object, ...]] | None = None,
        execute_results: list[int] | None = None,
    ) -> None:
        self.rows = rows or []
        self.execute_results = execute_results or [1]
        self.executed: list[tuple[str, tuple[object, ...]]] = []

    def execute(self, sql: str, params: tuple[object, ...] = ()) -> int:
        self.executed.append((sql, params))
        if self.execute_results:
            return self.execute_results.pop(0)
        return 1

    def fetchall(self) -> list[tuple[object, ...]]:
        return self.rows

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


class FakeConnection:
    def __init__(self, cursor: FakeCursor) -> None:
        self._cursor = cursor

    def cursor(self) -> FakeCursor:
        return self._cursor

    def __enter__(self) -> FakeConnection:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


class GuardedTableCursor(FakeCursor):
    def __init__(self, *, ready_flag: dict[str, bool], **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._ready_flag = ready_flag

    def execute(self, sql: str, params: tuple[object, ...] = ()) -> int:
        if "sib_long_term_memory" in sql and not self._ready_flag["ready"]:
            raise RuntimeError("table missing")
        return super().execute(sql, params)


def test_repository_lists_rows_as_memory_records() -> None:
    cursor = FakeCursor(
        rows=[
            (
                7,
                "alice",
                "fact",
                "Na cathodes prefer dry storage.",
                "storage",
                0.8,
                "2026-04-22T10:00:00",
            )
        ]
    )
    repo = MySQLMemoryRepository(
        AppSettings(memory_enabled=True),
        connection_factory=lambda: FakeConnection(cursor),
        ensure_table=lambda _: None,
    )

    records = repo.list_for_user("alice", 20)

    assert records == [
        MemoryRecord(
            id=7,
            user_id="alice",
            memory_type="fact",
            content="Na cathodes prefer dry storage.",
            source_query="storage",
            importance=0.8,
            created_at="2026-04-22T10:00:00",
        )
    ]


def test_repository_save_inserts_and_trims_by_limit() -> None:
    cursor = FakeCursor(execute_results=[1, 1])
    ensure_table_calls: list[AppSettings] = []
    settings = AppSettings(memory_enabled=True, memory_max_long_term=10)
    repo = MySQLMemoryRepository(
        settings,
        connection_factory=lambda: FakeConnection(cursor),
        ensure_table=lambda app_settings: ensure_table_calls.append(app_settings),
    )

    repo.save(
        MemoryRecord(
            user_id="alice",
            memory_type="fact",
            content="Store this",
            source_query="query",
            importance=0.6,
        )
    )

    assert ensure_table_calls == [settings]
    assert len(cursor.executed) == 2
    assert "INSERT INTO sib_long_term_memory" in cursor.executed[0][0]
    assert cursor.executed[0][1] == ("alice", "fact", "Store this", "query", 0.6)
    assert "DELETE FROM sib_long_term_memory" in cursor.executed[1][0]


def test_repository_list_bootstraps_table_before_query_on_clean_schema() -> None:
    ready = {"ready": False}
    cursor = GuardedTableCursor(ready_flag=ready, rows=[])
    repo = MySQLMemoryRepository(
        AppSettings(memory_enabled=True),
        connection_factory=lambda: FakeConnection(cursor),
        ensure_table=lambda _: ready.__setitem__("ready", True),
    )

    records = repo.list_for_user("alice", 20)

    assert records == []


def test_repository_delete_bootstraps_table_before_query_on_clean_schema() -> None:
    ready = {"ready": False}
    cursor = GuardedTableCursor(ready_flag=ready, execute_results=[0])
    repo = MySQLMemoryRepository(
        AppSettings(memory_enabled=True),
        connection_factory=lambda: FakeConnection(cursor),
        ensure_table=lambda _: ready.__setitem__("ready", True),
    )

    deleted = repo.delete(5, "alice")

    assert deleted is False


def test_repository_clear_bootstraps_table_before_query_on_clean_schema() -> None:
    ready = {"ready": False}
    cursor = GuardedTableCursor(ready_flag=ready, execute_results=[0])
    repo = MySQLMemoryRepository(
        AppSettings(memory_enabled=True),
        connection_factory=lambda: FakeConnection(cursor),
        ensure_table=lambda _: ready.__setitem__("ready", True),
    )

    deleted_count = repo.clear("alice")

    assert deleted_count == 0


def test_repository_delete_returns_false_when_no_rows_removed() -> None:
    cursor = FakeCursor(execute_results=[0])
    repo = MySQLMemoryRepository(
        AppSettings(memory_enabled=True),
        connection_factory=lambda: FakeConnection(cursor),
        ensure_table=lambda _: None,
    )

    deleted = repo.delete(5, "alice")

    assert deleted is False


def test_repository_clear_returns_deleted_count() -> None:
    cursor = FakeCursor(execute_results=[3])
    repo = MySQLMemoryRepository(
        AppSettings(memory_enabled=True),
        connection_factory=lambda: FakeConnection(cursor),
        ensure_table=lambda _: None,
    )

    deleted_count = repo.clear("alice")

    assert deleted_count == 3
