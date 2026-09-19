from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from backend.config.settings import AppSettings

CREATE_LONG_TERM_TABLE = """
CREATE TABLE IF NOT EXISTS sib_long_term_memory (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL,
    memory_type VARCHAR(64) NOT NULL DEFAULT 'fact',
    content TEXT NOT NULL,
    source_query TEXT,
    importance FLOAT NOT NULL DEFAULT 1.0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_user (user_id),
    INDEX idx_user_importance (user_id, importance DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""


@contextmanager
def mysql_connection(settings: AppSettings) -> Generator[Any, None, None]:
    import pymysql  # type: ignore[import-untyped]

    connection: Any = pymysql.connect(
        host=settings.mysql_host,
        port=settings.mysql_port,
        user=settings.mysql_user,
        password=settings.mysql_pass,
        database=settings.mysql_db,
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        yield connection
    finally:
        connection.close()


def ensure_long_term_memory_table(settings: AppSettings) -> None:
    with mysql_connection(settings) as conn, conn.cursor() as cursor:
        cursor.execute(CREATE_LONG_TERM_TABLE)
