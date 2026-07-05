from pathlib import Path

import pytest

from app.services.validation import ValidationErrorCode, validate_csv_file


def _write(path: Path, content: str, encoding: str = "utf-8") -> None:
    path.write_text(content, encoding=encoding)


def test_valid_minimal_csv(tmp_path: Path) -> None:
    csv_path = tmp_path / "valid.csv"
    _write(csv_path, "name,value\nalice,1\n")

    result = validate_csv_file(csv_path)

    assert result.valid is True
    assert result.row_count == 1
    assert result.column_count == 2


def test_rejects_empty_file(tmp_path: Path) -> None:
    csv_path = tmp_path / "empty.csv"
    csv_path.write_bytes(b"")

    result = validate_csv_file(csv_path)

    assert result.valid is False
    assert result.error is not None
    assert result.error.code == ValidationErrorCode.EMPTY_FILE


def test_rejects_missing_header(tmp_path: Path) -> None:
    csv_path = tmp_path / "no_header.csv"
    _write(csv_path, "\n")

    result = validate_csv_file(csv_path)

    assert result.valid is False
    assert result.error is not None
    assert result.error.code == ValidationErrorCode.MISSING_HEADER


def test_rejects_inconsistent_row_length(tmp_path: Path) -> None:
    csv_path = tmp_path / "bad_rows.csv"
    _write(csv_path, "a,b,c\n1,2\n3,4,5\n")

    result = validate_csv_file(csv_path)

    assert result.valid is False
    assert result.error is not None
    assert result.error.code == ValidationErrorCode.INCONSISTENT_ROWS


def test_rejects_no_data_rows(tmp_path: Path) -> None:
    csv_path = tmp_path / "header_only.csv"
    _write(csv_path, "a,b,c\n")

    result = validate_csv_file(csv_path)

    assert result.valid is False
    assert result.error is not None
    assert result.error.code == ValidationErrorCode.NO_DATA_ROWS


def test_accepts_utf16_csv(tmp_path: Path) -> None:
    csv_path = tmp_path / "utf16.csv"
    _write(csv_path, "name,value\nbob,2\n", encoding="utf-16")

    result = validate_csv_file(csv_path)

    assert result.valid is True


def test_rejects_disguised_zip(tmp_path: Path) -> None:
    csv_path = tmp_path / "fake.csv"
    csv_path.write_bytes(b"PK\x03\x04" + b"0" * 100)

    result = validate_csv_file(csv_path)

    assert result.valid is False
    assert result.error is not None
    assert result.error.code == ValidationErrorCode.DISGUISED_ARCHIVE


def test_rejects_binary_content(tmp_path: Path) -> None:
    csv_path = tmp_path / "binary.csv"
    csv_path.write_bytes(bytes(range(256)) * 4)

    result = validate_csv_file(csv_path)

    assert result.valid is False
    assert result.error is not None
    assert result.error.code == ValidationErrorCode.BINARY_CONTENT