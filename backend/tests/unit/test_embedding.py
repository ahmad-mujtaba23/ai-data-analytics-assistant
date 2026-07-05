import uuid
from unittest.mock import patch

import pytest

from app.services.embedding import compute_column_embeddings
from app.services.storage import duckdb_connection


@pytest.fixture
def duckdb_path(tmp_path, monkeypatch):
    path = tmp_path / "test.duckdb"
    monkeypatch.setattr("app.services.storage.settings.DUCKDB_PATH", str(path))
    return path


@patch("app.services.embedding.get_gemini_client")
def test_compute_column_embeddings_empty_schema(mock_client, duckdb_path) -> None:
    with duckdb_connection() as conn:
        result = compute_column_embeddings(conn, "missing", {})
    assert result == {}
    mock_client.return_value.embed_texts_sync.assert_not_called()


@patch("app.services.embedding.get_gemini_client")
def test_compute_column_embeddings_returns_mapping(mock_client, duckdb_path) -> None:
    mock_client.return_value.embed_texts_sync.return_value = [[0.1]]
    table = f"u_{uuid.uuid4().hex}"

    with duckdb_connection() as conn:
        conn.execute(f'CREATE TABLE "{table}" AS SELECT * FROM (VALUES (\'east\'), (\'west\')) t(region)')
        result = compute_column_embeddings(
            conn,
            table,
            {"region": "string"},
        )

    assert set(result.keys()) == {"region"}
    assert result["region"] == [0.1]