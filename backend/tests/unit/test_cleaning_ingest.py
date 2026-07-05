import json
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest

from app.services.cleaning import iter_csv_chunks, ingest_csv_to_duckdb, run_cleaning_pipeline
from app.services.storage import duckdb_connection, get_table_stats, table_exists, table_name


@pytest.fixture
def duckdb_path(tmp_path, monkeypatch):
    path = tmp_path / "test.duckdb"
    monkeypatch.setattr("app.services.storage.settings.DUCKDB_PATH", str(path))
    monkeypatch.setattr("app.services.cleaning.settings.DUCKDB_PATH", str(path))
    return path


def _write_csv(path: Path, rows: int) -> None:
    lines = ["id,value\n"]
    lines.extend(f"{i},{i * 10}\n" for i in range(rows))
    path.write_text("".join(lines), encoding="utf-8")


def test_iter_csv_chunks_respects_chunk_size(tmp_path) -> None:
    csv_path = tmp_path / "chunked.csv"
    _write_csv(csv_path, 150)

    chunks = list(iter_csv_chunks(csv_path, "utf-8", chunk_size=100))
    assert len(chunks) == 2
    assert len(chunks[0]) == 100
    assert len(chunks[1]) == 50


@patch("app.services.cleaning.get_gemini_client")
def test_ingest_small_csv_direct(mock_client_factory, duckdb_path, tmp_path) -> None:
    mock_client_factory.return_value.chat_completion_sync.return_value = json.dumps({})
    mock_client_factory.return_value.embed_texts_sync.return_value = []
    user_id = str(uuid.uuid4())
    dataset_id = str(uuid.uuid4())
    csv_path = tmp_path / "small.csv"
    _write_csv(csv_path, 5)

    with duckdb_connection() as conn:
        result = ingest_csv_to_duckdb(conn, csv_path, user_id, dataset_id, "utf-8")

    assert result.used_staging is True
    assert result.row_count == 5
    assert result.column_count == 2
    assert result.table_name == table_name(user_id, dataset_id)

    with duckdb_connection() as conn:
        assert table_exists(conn, result.table_name) is True
        assert get_table_stats(conn, result.table_name) == (5, 2)


@patch("app.services.cleaning.get_gemini_client")
def test_ingest_large_csv_via_staging(
    mock_client_factory, duckdb_path, tmp_path, monkeypatch
) -> None:
    mock_client_factory.return_value.chat_completion_sync.return_value = json.dumps({})
    monkeypatch.setattr("app.services.cleaning.settings.CHUNK_ROW_COUNT", 100)
    user_id = str(uuid.uuid4())
    dataset_id = str(uuid.uuid4())
    csv_path = tmp_path / "large.csv"
    _write_csv(csv_path, 150)

    with duckdb_connection() as conn:
        result = ingest_csv_to_duckdb(conn, csv_path, user_id, dataset_id, "utf-8")

    assert result.used_staging is True
    assert result.row_count == 150
    assert result.column_count == 2