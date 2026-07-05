import json
import uuid
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from app.services.cleaning import (
    apply_chunk_cleaning,
    build_column_name_mapping,
    clean_whitespace,
    handle_missing_values,
    run_cleaning_pipeline,
    sanitise_column_name,
)
from app.services.storage import duckdb_connection, get_table_stats, table_exists


@pytest.fixture
def duckdb_path(tmp_path, monkeypatch):
    path = tmp_path / "test.duckdb"
    monkeypatch.setattr("app.services.storage.settings.DUCKDB_PATH", str(path))
    monkeypatch.setattr("app.services.cleaning.settings.DUCKDB_PATH", str(path))
    return path


def test_clean_whitespace_maps_null_like_values() -> None:
    frame = pd.DataFrame({"value": [" N/A ", "null", "ok"]})
    cleaned = clean_whitespace(frame)
    assert pd.isna(cleaned.loc[0, "value"])
    assert pd.isna(cleaned.loc[1, "value"])
    assert cleaned.loc[2, "value"] == "ok"


def test_handle_missing_values_drops_all_null_rows() -> None:
    frame = pd.DataFrame({"a": ["", "N/A"], "b": ["null", ""]})
    cleaned = handle_missing_values(frame)
    assert cleaned.empty


def test_sanitise_column_name_edge_cases() -> None:
    used: set[str] = set()
    assert sanitise_column_name("Customer ID", used) == "Customer_ID"
    assert sanitise_column_name("123", used) == "col_123"
    assert sanitise_column_name("", used) == "col_unnamed"
    assert sanitise_column_name("Customer ID", used) == "Customer_ID_2"


def test_build_column_name_mapping_collision() -> None:
    mapping = build_column_name_mapping(["a-b", "a b", "a_b"])
    assert len(set(mapping.values())) == 3


def test_apply_chunk_cleaning_strips_and_dedupes_input_rows() -> None:
    frame = pd.DataFrame({"name": [" alice ", "alice"], "value": ["1", "1"]})
    cleaned = apply_chunk_cleaning(frame)
    assert len(cleaned) == 2


def _write_csv(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


@patch("app.services.cleaning.get_gemini_client")
def test_run_cleaning_pipeline_renames_dedupes_and_ai_maps(
    mock_client_factory,
    duckdb_path,
    tmp_path,
):
    mock_client = mock_client_factory.return_value
    mock_client.chat_completion_sync.return_value = json.dumps(
        {"East": "east", "EAST": "east", "west": "west"}
    )

    user_id = str(uuid.uuid4())
    dataset_id = str(uuid.uuid4())
    csv_path = tmp_path / "messy.csv"
    _write_csv(
        csv_path,
        "Region,Value\n"
        "East,1\n"
        "EAST,2\n"
        "west,3\n"
        "East,1\n",
    )

    with duckdb_connection() as conn:
        result = run_cleaning_pipeline(conn, csv_path, user_id, dataset_id, "utf-8")

    assert result.column_name_mapping["Region"] == "Region"
    assert result.row_count == 3
    assert result.cleaning_report["rows_removed"] == 1
    assert "Region" in result.cleaning_report["ai_mappings_applied"]


@patch("app.services.cleaning.get_gemini_client")
def test_ai_standardisation_skipped_for_high_cardinality(
    mock_client_factory,
    duckdb_path,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr("app.services.cleaning.settings.AI_STANDARDISATION_MAX_DISTINCT", 5)
    mock_client = mock_client_factory.return_value

    user_id = str(uuid.uuid4())
    dataset_id = str(uuid.uuid4())
    csv_path = tmp_path / "high_card.csv"
    rows = ["id,category\n"] + [f"{i},cat{i}\n" for i in range(10)]
    _write_csv(csv_path, "".join(rows))

    with duckdb_connection() as conn:
        result = run_cleaning_pipeline(conn, csv_path, user_id, dataset_id, "utf-8")

    assert result.cleaning_report["ai_mappings_applied"] == {}
    mock_client.chat_completion_sync.assert_not_called()


@patch("app.services.cleaning.get_gemini_client")
def test_ai_failure_does_not_fail_pipeline(
    mock_client_factory,
    duckdb_path,
    tmp_path,
):
    mock_client = mock_client_factory.return_value
    mock_client.chat_completion_sync.side_effect = RuntimeError("Gemini down")

    user_id = str(uuid.uuid4())
    dataset_id = str(uuid.uuid4())
    csv_path = tmp_path / "resilient.csv"
    _write_csv(csv_path, "region\nEast\nWest\n")

    with duckdb_connection() as conn:
        result = run_cleaning_pipeline(conn, csv_path, user_id, dataset_id, "utf-8")

    assert result.row_count == 2
    with duckdb_connection() as conn:
        assert table_exists(conn, result.table_name) is True


def test_run_cleaning_pipeline_empty_after_cleaning_raises(tmp_path, duckdb_path):
    user_id = str(uuid.uuid4())
    dataset_id = str(uuid.uuid4())
    csv_path = tmp_path / "all_null.csv"
    _write_csv(csv_path, "a,b\nN/A,null\n,\n")

    with duckdb_connection() as conn:
        with pytest.raises(ValueError, match="no data rows"):
            run_cleaning_pipeline(conn, csv_path, user_id, dataset_id, "utf-8")