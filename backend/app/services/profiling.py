"""Dataset profiling — Phase 3."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

NULL_LIKE = {"", "na", "n/a", "null", "none", "-"}
DATE_PATTERNS = (
    re.compile(r"^\d{4}-\d{2}-\d{2}$"),
    re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$"),
    re.compile(r"^\d{4}/\d{1,2}/\d{1,2}$"),
)
BOOL_VALUES = {"true", "false", "1", "0", "yes", "no"}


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


def _looks_like_date(value: str) -> bool:
    text = value.strip()
    return any(pattern.match(text) for pattern in DATE_PATTERNS)


def _infer_column_type(series: pd.Series) -> str:
    non_null = series[~series.apply(_is_null_like)]
    if non_null.empty:
        return "string"

    as_str = non_null.astype(str).str.strip()
    lower = as_str.str.lower()
    if lower.isin(BOOL_VALUES).all():
        return "boolean"
    numeric = pd.to_numeric(as_str, errors="coerce")
    if numeric.notna().mean() >= 0.8:
        if (numeric.dropna() % 1 == 0).all():
            return "integer"
        return "float"
    sample = as_str.head(50).tolist()
    if sample and sum(_looks_like_date(value) for value in sample) / len(sample) >= 0.8:
        return "date"
    return "string"


@dataclass(frozen=True)
class ProfilingResult:
    schema: dict[str, str]
    statistics: dict
    profiling_report: dict


def profile_csv(path: Path, encoding: str) -> ProfilingResult:
    frame = pd.read_csv(
        path,
        encoding=_pandas_encoding(encoding),
        dtype=str,
        keep_default_na=False,
    )
    row_count = len(frame)
    duplicate_rows = int(frame.duplicated().sum())

    columns_report = []
    schema: dict[str, str] = {}
    for column in frame.columns:
        series = frame[column]
        null_count = int(series.apply(_is_null_like).sum())
        non_null = series[~series.apply(_is_null_like)]
        distinct_count = int(non_null.nunique()) if not non_null.empty else 0
        dtype = _infer_column_type(series)
        schema[str(column)] = dtype
        samples = [str(value) for value in non_null.head(5).tolist()]
        columns_report.append(
            {
                "name": str(column),
                "dtype": dtype,
                "null_count": null_count,
                "distinct_count": distinct_count,
                "sample_values": samples,
            }
        )

    statistics = {
        "row_count": row_count,
        "column_count": len(frame.columns),
        "duplicate_rows": duplicate_rows,
        "file_size_bytes": path.stat().st_size,
    }
    profiling_report = {
        "columns": columns_report,
        "row_count": row_count,
        "duplicate_rows": duplicate_rows,
    }
    return ProfilingResult(
        schema=schema,
        statistics=statistics,
        profiling_report=profiling_report,
    )