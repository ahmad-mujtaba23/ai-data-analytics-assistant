import uuid

import pytest

from app.services.storage import (
    drop_table_if_exists,
    duckdb_connection,
    get_table_stats,
    promote_staging_to_final,
    staging_table_name,
    table_exists,
    table_name,
)


@pytest.fixture
def duckdb_path(tmp_path, monkeypatch):
    path = tmp_path / "test.duckdb"
    monkeypatch.setattr("app.services.storage.settings.DUCKDB_PATH", str(path))
    return path


def test_table_name_replaces_hyphens() -> None:
    user_id = "7f3e2a91-b4c8-d5e6-f7a8-9b0c1d2e3f4a"
    dataset_id = "a12b-c34d-e56f-7890-abcd-ef1234567890"
    name = table_name(user_id, dataset_id)
    assert "-" not in name
    assert name.startswith("u_")
    assert staging_table_name(user_id, dataset_id) == f"{name}_staging"


def test_table_lifecycle(duckdb_path) -> None:
    final = table_name(str(uuid.uuid4()), str(uuid.uuid4()))
    staging = f"{final}_staging"

    with duckdb_connection() as conn:
        conn.execute(f'CREATE TABLE "{staging}" AS SELECT 1 AS a, 2 AS b')
        assert table_exists(conn, staging) is True
        assert table_exists(conn, final) is False

        promote_staging_to_final(conn, staging, final)
        assert table_exists(conn, final) is True

        row_count, column_count = get_table_stats(conn, final)
        assert row_count == 1
        assert column_count == 2

        drop_table_if_exists(conn, final)
        assert table_exists(conn, final) is False