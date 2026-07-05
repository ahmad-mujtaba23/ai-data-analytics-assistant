"""Column embedding utilities — Phase 3 profile time; Phase 4 selection."""

from __future__ import annotations

from app.services.openrouter import get_gemini_client


def _sample_values(conn, table_name: str, column: str, limit: int = 3) -> list[str]:
    rows = conn.execute(
        f'''
        SELECT DISTINCT "{column}"
        FROM "{table_name}"
        WHERE "{column}" IS NOT NULL
        ORDER BY "{column}"
        LIMIT {limit}
        '''
    ).fetchall()
    return [str(row[0]) for row in rows]


def compute_column_embeddings(
    conn,
    table_name: str,
    schema: dict[str, str],
) -> dict[str, list[float]]:
    if not schema:
        return {}

    columns = list(schema.keys())
    texts = []
    for column in columns:
        samples = _sample_values(conn, table_name, column)
        dtype = schema.get(column, "string")
        sample_text = ", ".join(samples) if samples else "none"
        texts.append(f"column: {column}, type: {dtype}, samples: {sample_text}")

    client = get_gemini_client()
    vectors = client.embed_texts_sync(texts)
    return {column: vector for column, vector in zip(columns, vectors, strict=True)}