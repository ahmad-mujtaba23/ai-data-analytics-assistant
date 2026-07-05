#!/bin/bash
set -euo pipefail

API_URL="${API_URL:-http://localhost:8000}"
DUCKDB_PATH="${DUCKDB_PATH:-/data/duckdb/analytics.duckdb}"

echo "==> Checking API health..."
curl -fsS "${API_URL}/health" | grep -q '"status":"ok"'

echo "==> Checking DuckDB directory..."
if [ ! -d "$(dirname "${DUCKDB_PATH}")" ]; then
  echo "DuckDB parent directory missing: $(dirname "${DUCKDB_PATH}")"
  exit 1
fi

echo "Health check passed."