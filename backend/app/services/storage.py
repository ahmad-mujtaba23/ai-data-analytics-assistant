import os
import re
from collections.abc import Generator
from contextlib import contextmanager

import duckdb

from app.core.config import settings


def _ensure_parent_dir() -> None:
    parent = os.path.dirname(settings.DUCKDB_PATH)
    if parent:
        os.makedirs(parent, exist_ok=True)


def table_name(user_id: str, dataset_id: str) -> str:
    """Canonical DuckDB table name: u_{user_id}_{dataset_id} (hyphens → underscores)."""
    safe_user = re.sub(r"[^a-zA-Z0-9_]", "_", str(user_id))
    safe_dataset = re.sub(r"[^a-zA-Z0-9_]", "_", str(dataset_id))
    return f"u_{safe_user}_{safe_dataset}"


def staging_table_name(user_id: str, dataset_id: str) -> str:
    return f"{table_name(user_id, dataset_id)}_staging"


def get_duckdb_connection(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    _ensure_parent_dir()
    return duckdb.connect(
        database=settings.DUCKDB_PATH,
        read_only=read_only,
        config={
            "memory_limit": settings.DUCKDB_MEMORY_LIMIT,
            "threads": "2",
        },
    )


@contextmanager
def duckdb_connection(read_only: bool = False) -> Generator[duckdb.DuckDBPyConnection, None, None]:
    conn = get_duckdb_connection(read_only=read_only)
    try:
        yield conn
    finally:
        conn.close()


def table_exists(conn: duckdb.DuckDBPyConnection, name: str) -> bool:
    result = conn.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.tables
        WHERE table_schema = 'main' AND table_name = ?
        """,
        [name],
    ).fetchone()
    return bool(result and result[0] > 0)


def drop_table_if_exists(conn: duckdb.DuckDBPyConnection, name: str) -> None:
    conn.execute(f'DROP TABLE IF EXISTS "{name}"')


def get_table_stats(conn: duckdb.DuckDBPyConnection, name: str) -> tuple[int, int]:
    row_count = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
    column_count = conn.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.columns
        WHERE table_schema = 'main' AND table_name = ?
        """,
        [name],
    ).fetchone()[0]
    return int(row_count), int(column_count)


def promote_staging_to_final(
    conn: duckdb.DuckDBPyConnection,
    staging: str,
    final: str,
) -> None:
    drop_table_if_exists(conn, final)
    conn.execute(f'CREATE TABLE "{final}" AS SELECT * FROM "{staging}"')