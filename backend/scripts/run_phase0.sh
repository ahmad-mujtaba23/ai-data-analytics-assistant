#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
source .venv/bin/activate

echo "=== 1. Verify Supabase API keys ==="
python scripts/verify_supabase.py || true

echo ""
echo "=== 2. Run Alembic migrations (needs working DATABASE_URL) ==="
if python scripts/verify_setup.py 2>/dev/null | grep -q "database connection successful"; then
  alembic upgrade head
  echo "Migrations applied."
else
  echo "SKIP: Fix DATABASE_URL first (Session pooler URI from Supabase dashboard)."
  echo "      Or run scripts/001_schema.sql in Supabase → SQL Editor."
fi

echo ""
echo "=== 3. Unit tests ==="
pytest tests/unit/test_security.py tests/unit/test_health.py -q

echo ""
echo "=== 4. Start API ==="
echo "Run: uvicorn app.main:app --reload --port 8000"