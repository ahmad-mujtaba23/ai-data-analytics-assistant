"""CSV cleaning + ingest pipeline — Phase 2 ingest, Phase 3 full cleaning."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import datetime
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from app.core.config import settings
from app.services.openrouter import get_gemini_client
from app.services.storage import (
    drop_table_if_exists,
    get_table_stats,
    promote_staging_to_final,
    staging_table_name,
    table_name,
)

NULL_LIKE = {"", "na", "n/a", "null", "none", "-", "nan"}
DATE_FORMAT = "%Y-%m-%d"


@dataclass(frozen=True)
class IngestResult:
    table_name: str
    row_count: int
    column_count: int
    used_staging: bool


@dataclass(frozen=True)
class CleaningResult:
    table_name: str
    row_count: int
    column_count: int
    column_name_mapping: dict[str, str]
    cleaning_report: dict


def _pandas_encoding(encoding: str) -> str:
    if encoding in {"utf-8-sig", "utf-8"}:
        return "utf-8"
    return encoding


def _is_null_like(value: object) -> bool:
    if value is None or pd.isna(value):
        return True
    if isinstance(value, str):
        return value.strip().lower() in NULL_LIKE
    return False


def iter_csv_chunks(
    path: Path,
    encoding: str,
    chunk_size: int | None = None,
) -> Iterator[pd.DataFrame]:
    size = chunk_size or settings.CHUNK_ROW_COUNT
    yield from pd.read_csv(
        path,
        encoding=_pandas_encoding(encoding),
        chunksize=size,
        dtype=str,
        keep_default_na=False,
    )


def handle_missing_values(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    mask = frame.apply(lambda row: all(_is_null_like(value) for value in row), axis=1)
    return frame.loc[~mask].copy()


def clean_whitespace(frame: pd.DataFrame) -> pd.DataFrame:
    cleaned = frame.copy()
    for column in cleaned.columns:
        cleaned[column] = cleaned[column].apply(
            lambda value: pd.NA
            if _is_null_like(value)
            else str(value).strip()
            if isinstance(value, str) or not pd.isna(value)
            else pd.NA
        )
    return cleaned


def _parse_to_iso(value: str) -> str | None:
    text = value.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).strftime(DATE_FORMAT)
        except ValueError:
            continue
    return None


def _format_date_value(value: object) -> object:
    if _is_null_like(value):
        return pd.NA
    iso = _parse_to_iso(str(value))
    return iso if iso else str(value).strip()


def _column_looks_date(series: pd.Series) -> bool:
    non_null = series[~series.apply(_is_null_like)]
    if non_null.empty:
        return False
    sample = non_null.astype(str).str.strip().head(50).tolist()
    parsed = sum(1 for value in sample if _parse_to_iso(value) is not None)
    return parsed / len(sample) >= 0.8


def standardise_dates(frame: pd.DataFrame) -> pd.DataFrame:
    cleaned = frame.copy()
    for column in cleaned.columns:
        series = cleaned[column]
        if not _column_looks_date(series):
            continue
        cleaned[column] = series.apply(_format_date_value)
    return cleaned


def _format_numeric_value(value: object) -> object:
    if _is_null_like(value):
        return pd.NA
    numeric = pd.to_numeric(str(value), errors="coerce")
    if pd.isna(numeric):
        return str(value).strip()
    if float(numeric).is_integer():
        return str(int(numeric))
    return str(numeric)


def infer_and_cast(frame: pd.DataFrame) -> pd.DataFrame:
    cleaned = frame.copy()
    for column in cleaned.columns:
        series = cleaned[column]
        non_null = series[~series.apply(_is_null_like)]
        if non_null.empty:
            continue
        numeric = pd.to_numeric(non_null.astype(str).str.strip(), errors="coerce")
        if numeric.notna().mean() >= 0.8:
            cleaned[column] = series.apply(_format_numeric_value)
    return cleaned


def sanitise_column_name(name: str, used: set[str]) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", str(name))
    cleaned = cleaned.strip("_")
    if len(cleaned) > 64:
        cleaned = cleaned[:64]
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"col_{cleaned}" if cleaned else "col_unnamed"
    base = cleaned
    suffix = 2
    while cleaned in used:
        cleaned = f"{base}_{suffix}"
        suffix += 1
    used.add(cleaned)
    return cleaned


def build_column_name_mapping(columns: list[str]) -> dict[str, str]:
    used: set[str] = set()
    mapping: dict[str, str] = {}
    for column in columns:
        mapping[str(column)] = sanitise_column_name(str(column), used)
    return mapping


def apply_chunk_cleaning(frame: pd.DataFrame) -> pd.DataFrame:
    cleaned = handle_missing_values(frame)
    cleaned = clean_whitespace(cleaned)
    cleaned = standardise_dates(cleaned)
    return infer_and_cast(cleaned)


def _append_chunk(conn, staging: str, chunk: pd.DataFrame, first_chunk: bool) -> bool:
    if chunk.empty:
        return first_chunk
    conn.register("chunk_df", chunk)
    if first_chunk:
        conn.execute(f'CREATE TABLE "{staging}" AS SELECT * FROM chunk_df')
        first_chunk = False
    else:
        conn.execute(f'INSERT INTO "{staging}" SELECT * FROM chunk_df')
    conn.unregister("chunk_df")
    return first_chunk


def _rename_staging_columns(conn, staging: str, mapping: dict[str, str]) -> None:
    columns = [
        row[0]
        for row in conn.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'main' AND table_name = ?
            ORDER BY ordinal_position
            """,
            [staging],
        ).fetchall()
    ]
    if not columns:
        return
    select_parts = []
    for column in columns:
        new_name = mapping.get(column, column)
        select_parts.append(f'"{column}" AS "{new_name}"')
    renamed = f"{staging}_renamed"
    drop_table_if_exists(conn, renamed)
    conn.execute(
        f'CREATE TABLE "{renamed}" AS SELECT {", ".join(select_parts)} FROM "{staging}"'
    )
    drop_table_if_exists(conn, staging)
    conn.execute(f'ALTER TABLE "{renamed}" RENAME TO "{staging}"')


def _deduplicate_to_final(conn, staging: str, final: str) -> None:
    drop_table_if_exists(conn, final)
    conn.execute(f'CREATE TABLE "{final}" AS SELECT DISTINCT * FROM "{staging}"')


def _quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _eligible_for_ai_standardisation(conn, table: str, column: str) -> bool:
    distinct_count = conn.execute(
        f'SELECT COUNT(DISTINCT "{column}") FROM "{table}" WHERE "{column}" IS NOT NULL'
    ).fetchone()[0]
    return 2 <= int(distinct_count) <= settings.AI_STANDARDISATION_MAX_DISTINCT


def _ai_standardise_column(conn, table: str, column: str) -> dict[str, str] | None:
    if not _eligible_for_ai_standardisation(conn, table, column):
        return None

    values = [
        row[0]
        for row in conn.execute(
            f'''
            SELECT DISTINCT "{column}"
            FROM "{table}"
            WHERE "{column}" IS NOT NULL
            ORDER BY "{column}"
            LIMIT {settings.AI_STANDARDISATION_SAMPLE_SIZE}
            '''
        ).fetchall()
    ]
    if len(values) < 2:
        return None

    prompt = (
        "Standardise categorical values to a canonical form. "
        "Return ONLY valid JSON object mapping each input value to its standard value. "
        f"Values: {json.dumps(values)}"
    )
    client = get_gemini_client()
    response = client.chat_completion_sync(
        [
            {"role": "system", "content": "You return only JSON objects."},
            {"role": "user", "content": prompt},
        ]
    )
    text = response.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    mapping = json.loads(text)
    if not isinstance(mapping, dict) or not mapping:
        return None

    case_parts = []
    for raw, standard in mapping.items():
        case_parts.append(f"WHEN {_quote(raw)} THEN {_quote(str(standard))}")
    case_expr = " ".join(case_parts)
    conn.execute(
        f'''
        UPDATE "{table}"
        SET "{column}" = CASE "{column}" {case_expr} ELSE "{column}" END
        '''
    )
    return {str(k): str(v) for k, v in mapping.items()}


def run_cleaning_pipeline(
    conn,
    csv_path: Path,
    user_id: str,
    dataset_id: str,
    encoding: str,
) -> CleaningResult:
    staging = staging_table_name(user_id, dataset_id)
    final = table_name(user_id, dataset_id)
    drop_table_if_exists(conn, staging)
    drop_table_if_exists(conn, final)

    rows_before = 0
    first_chunk = True
    original_columns: list[str] | None = None

    for chunk in iter_csv_chunks(csv_path, encoding):
        cleaned_chunk = apply_chunk_cleaning(chunk)
        rows_before += len(cleaned_chunk)
        if original_columns is None and not cleaned_chunk.empty:
            original_columns = [str(col) for col in cleaned_chunk.columns]
        first_chunk = _append_chunk(conn, staging, cleaned_chunk, first_chunk)

    if first_chunk:
        raise ValueError("CSV has no data rows to clean")

    column_name_mapping = build_column_name_mapping(original_columns or [])
    _rename_staging_columns(conn, staging, column_name_mapping)
    _deduplicate_to_final(conn, staging, final)
    drop_table_if_exists(conn, staging)

    ai_mappings: dict[str, dict[str, str]] = {}
    columns = [
        row[0]
        for row in conn.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'main' AND table_name = ?
            ORDER BY ordinal_position
            """,
            [final],
        ).fetchall()
    ]
    for column in columns:
        non_null = conn.execute(
            f'SELECT COUNT(*) FROM "{final}" WHERE "{column}" IS NOT NULL'
        ).fetchone()[0]
        if int(non_null) == 0:
            continue
        try:
            applied = _ai_standardise_column(conn, final, column)
            if applied:
                ai_mappings[column] = applied
        except (json.JSONDecodeError, RuntimeError, KeyError, TypeError):
            continue

    row_count, column_count = get_table_stats(conn, final)
    cleaning_report = {
        "steps_applied": [
            "missing_values",
            "whitespace",
            "dates",
            "types",
            "column_rename",
            "dedupe",
            "ai_standardise",
        ],
        "rows_before": rows_before,
        "rows_after": row_count,
        "rows_removed": max(0, rows_before - row_count),
        "columns_renamed": column_name_mapping,
        "ai_mappings_applied": ai_mappings,
    }
    return CleaningResult(
        table_name=final,
        row_count=row_count,
        column_count=column_count,
        column_name_mapping=column_name_mapping,
        cleaning_report=cleaning_report,
    )


def ingest_csv_to_duckdb(
    conn,
    csv_path: Path,
    user_id: str,
    dataset_id: str,
    encoding: str,
) -> IngestResult:
    """Backward-compatible raw ingest wrapper used by older tests."""
    result = run_cleaning_pipeline(conn, csv_path, user_id, dataset_id, encoding)
    return IngestResult(
        table_name=result.table_name,
        row_count=result.row_count,
        column_count=result.column_count,
        used_staging=True,
    )