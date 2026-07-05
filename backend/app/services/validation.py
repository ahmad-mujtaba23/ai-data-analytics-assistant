"""File validation layer — Phase 1."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from charset_normalizer import from_bytes

ZIP_MAGIC = b"PK\x03\x04"
GZIP_MAGIC = b"\x1f\x8b"
SAMPLE_ROW_LIMIT = 1000
MAX_SNIFF_BYTES = 8192
ACCEPTED_ENCODINGS = {"utf-8", "utf-16", "utf-16le", "utf-16be", "ascii"}


class ValidationErrorCode(str, Enum):
    EMPTY_FILE = "empty_file"
    DISGUISED_ARCHIVE = "disguised_archive"
    BINARY_CONTENT = "binary_content"
    INVALID_ENCODING = "invalid_encoding"
    MISSING_HEADER = "missing_header"
    INCONSISTENT_ROWS = "inconsistent_rows"
    NO_DATA_ROWS = "no_data_rows"


@dataclass(frozen=True)
class ValidationError:
    code: ValidationErrorCode
    message: str


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    error: ValidationError | None = None
    encoding: str | None = None
    row_count: int = 0
    column_count: int = 0


def validate_csv_file(path: Path) -> ValidationResult:
    if not path.exists() or path.stat().st_size == 0:
        return ValidationResult(
            valid=False,
            error=ValidationError(
                code=ValidationErrorCode.EMPTY_FILE,
                message="File is empty",
            ),
        )

    header = path.read_bytes()[:8]
    if header.startswith(ZIP_MAGIC) or header.startswith(GZIP_MAGIC):
        return ValidationResult(
            valid=False,
            error=ValidationError(
                code=ValidationErrorCode.DISGUISED_ARCHIVE,
                message="File appears to be a compressed archive, not CSV",
            ),
        )

    raw = path.read_bytes()
    is_utf16 = raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff")
    if not is_utf16 and _looks_binary(raw[:MAX_SNIFF_BYTES]):
        return ValidationResult(
            valid=False,
            error=ValidationError(
                code=ValidationErrorCode.BINARY_CONTENT,
                message="File contains non-text binary content",
            ),
        )

    encoding = _detect_encoding(raw)
    if encoding is None:
        return ValidationResult(
            valid=False,
            error=ValidationError(
                code=ValidationErrorCode.INVALID_ENCODING,
                message="Could not detect UTF-8 or UTF-16 encoding",
            ),
        )

    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        return ValidationResult(
            valid=False,
            error=ValidationError(
                code=ValidationErrorCode.INVALID_ENCODING,
                message=f"File is not valid {encoding}",
            ),
        )

    return _validate_csv_text(text, encoding)


def _looks_binary(sample: bytes) -> bool:
    if not sample:
        return False
    if b"\x00" in sample:
        return True
    text_chars = bytearray({7, 8, 9, 10, 12, 13, 27} | set(range(32, 127)))
    non_text = sum(byte not in text_chars for byte in sample)
    return non_text / len(sample) > 0.30


def _detect_encoding(raw: bytes) -> str | None:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return "utf-16"
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"

    result = from_bytes(raw).best()
    if result is None:
        return None

    encoding = result.encoding.lower().replace("_", "-")
    if encoding in ACCEPTED_ENCODINGS or encoding.startswith("utf-8"):
        return "utf-8-sig" if encoding == "utf-8-sig" else encoding
    if encoding.startswith("utf-16"):
        return encoding
    return None


def _validate_csv_text(text: str, encoding: str) -> ValidationResult:
    lines = text.splitlines()
    if not lines:
        return ValidationResult(
            valid=False,
            error=ValidationError(
                code=ValidationErrorCode.EMPTY_FILE,
                message="File is empty",
            ),
        )

    reader = csv.reader(lines)
    try:
        header = next(reader)
    except StopIteration:
        return ValidationResult(
            valid=False,
            error=ValidationError(
                code=ValidationErrorCode.MISSING_HEADER,
                message="CSV has no header row",
            ),
        )

    if not header or all(not col.strip() for col in header):
        return ValidationResult(
            valid=False,
            error=ValidationError(
                code=ValidationErrorCode.MISSING_HEADER,
                message="CSV header row is empty",
            ),
        )

    expected_cols = len(header)
    data_rows = 0

    for row in reader:
        if not row or all(not cell.strip() for cell in row):
            continue
        if len(row) != expected_cols:
            return ValidationResult(
                valid=False,
                error=ValidationError(
                    code=ValidationErrorCode.INCONSISTENT_ROWS,
                    message=(
                        f"Row {data_rows + 2} has {len(row)} columns; "
                        f"expected {expected_cols}"
                    ),
                ),
            )
        data_rows += 1
        if data_rows > SAMPLE_ROW_LIMIT:
            break

    if data_rows == 0:
        return ValidationResult(
            valid=False,
            error=ValidationError(
                code=ValidationErrorCode.NO_DATA_ROWS,
                message="CSV has a header but no data rows",
            ),
        )

    return ValidationResult(
        valid=True,
        encoding=encoding,
        row_count=data_rows,
        column_count=expected_cols,
    )