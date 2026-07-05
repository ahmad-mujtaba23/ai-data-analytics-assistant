#!/usr/bin/env python3
"""Live smoke test for Gemini API + Phase 3 AI standardisation."""

from __future__ import annotations

import json
import sys
import tempfile
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.services.cleaning import run_cleaning_pipeline
from app.services.openrouter import get_gemini_client
from app.services.storage import duckdb_connection, table_name


def test_client() -> None:
    client = get_gemini_client()
    print(f"base_url: {settings.GEMINI_BASE_URL}")
    print(f"chat_model: {settings.GEMINI_MODEL}")
    print(f"embedding_model: {settings.GEMINI_EMBEDDING_MODEL}")

    vectors = client.embed_texts_sync(
        ["column: region, type: string, samples: East, West"]
    )
    assert vectors and len(vectors[0]) > 0, "embedding returned empty"
    print(f"embedding_dims: {len(vectors[0])}")

    response = client.chat_completion_sync(
        [
            {"role": "system", "content": "You return only JSON objects."},
            {
                "role": "user",
                "content": (
                    "Standardise categorical values to a canonical form. "
                    "Return ONLY valid JSON object mapping each input value "
                    'to its standard value. Values: ["East", "EAST", "west"]'
                ),
            },
        ]
    )
    text = response.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    mapping = json.loads(text)
    assert isinstance(mapping, dict) and mapping, "chat returned invalid JSON"
    print(f"chat_mapping: {mapping}")


def test_ai_standardisation_pipeline() -> None:
    user_id = str(uuid.uuid4())
    dataset_id = str(uuid.uuid4())
    duckdb_file = Path(tempfile.gettempdir()) / f"gemini_live_{dataset_id}.duckdb"

    csv_content = "Region,Value\nEast,1\nEAST,2\nwest,3\nEast,1\n"
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as handle:
        handle.write(csv_content)
        csv_path = Path(handle.name)

    try:
        settings.DUCKDB_PATH = str(duckdb_file)
        with duckdb_connection() as conn:
            result = run_cleaning_pipeline(
                conn, csv_path, user_id, dataset_id, "utf-8"
            )

        ai_applied = result.cleaning_report.get("ai_mappings_applied", {})
        print(f"row_count: {result.row_count}")
        print(f"rows_removed: {result.cleaning_report.get('rows_removed')}")
        print(f"ai_mappings_applied: {ai_applied}")

        assert ai_applied, "AI standardisation did not run or returned no mapping"
        assert "Region" in ai_applied, "Region column was not AI-standardised"

        final = table_name(user_id, dataset_id)
        with duckdb_connection() as conn:
            regions = [
                row[0]
                for row in conn.execute(
                    f'SELECT DISTINCT "Region" FROM "{final}" ORDER BY 1'
                ).fetchall()
            ]
        print(f"distinct_regions_after: {regions}")
        assert len(regions) <= 2, f"expected canonical regions, got {regions}"
    finally:
        csv_path.unlink(missing_ok=True)
        duckdb_file.unlink(missing_ok=True)


def main() -> int:
    print("=== Gemini Live Test ===\n")
    try:
        print("1) Direct API client (embed + chat)...")
        test_client()
        print("   OK\n")

        print("2) Phase 3 cleaning pipeline with live AI standardisation...")
        test_ai_standardisation_pipeline()
        print("   OK\n")

        print("ALL LIVE TESTS PASSED")
        return 0
    except Exception as exc:
        print(f"FAIL — {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())