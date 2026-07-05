from pathlib import Path

from app.services.profiling import profile_csv


def _write(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def test_profile_detects_nulls_and_duplicates(tmp_path: Path) -> None:
    csv_path = tmp_path / "messy.csv"
    _write(
        csv_path,
        "name,amount,active\n"
        "alice,N/A,true\n"
        "bob,10,yes\n"
        "alice,N/A,true\n"
        ",,\n",
    )

    result = profile_csv(csv_path, "utf-8")

    assert result.statistics["row_count"] == 4
    assert result.statistics["duplicate_rows"] == 1
    name_col = next(col for col in result.profiling_report["columns"] if col["name"] == "name")
    assert name_col["null_count"] == 1
    assert name_col["distinct_count"] == 2
    assert result.schema["amount"] in {"string", "integer", "float"}


def test_profile_empty_columns(tmp_path: Path) -> None:
    csv_path = tmp_path / "empty_col.csv"
    _write(csv_path, "only_col\nN/A\nnull\n")

    result = profile_csv(csv_path, "utf-8")
    column = result.profiling_report["columns"][0]
    assert column["null_count"] == 2
    assert column["distinct_count"] == 0


def test_profile_date_like_column(tmp_path: Path) -> None:
    csv_path = tmp_path / "dates.csv"
    _write(csv_path, "created\n2024-01-01\n2024-02-01\n")

    result = profile_csv(csv_path, "utf-8")
    assert result.schema["created"] == "date"


def test_profile_single_row_no_duplicates(tmp_path: Path) -> None:
    csv_path = tmp_path / "single.csv"
    _write(csv_path, "id\n1\n")

    result = profile_csv(csv_path, "utf-8")
    assert result.statistics["duplicate_rows"] == 0
    assert result.statistics["row_count"] == 1