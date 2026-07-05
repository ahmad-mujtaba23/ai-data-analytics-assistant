#!/usr/bin/env python3
"""Verify Phase 0 prerequisites. Run from backend/: python scripts/verify_setup.py"""

import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psycopg2

from app.core.config import settings


def check_database() -> bool:
    parsed = urlparse(settings.DATABASE_URL)
    password = unquote(parsed.password or "")
    host = parsed.hostname or ""
    port = parsed.port or 5432
    user = parsed.username or "postgres"
    dbname = (parsed.path or "/postgres").lstrip("/")

    print(f"Testing DB: {user}@{host}:{port}/{dbname}")
    try:
        conn = psycopg2.connect(
            host=host,
            port=port,
            dbname=dbname,
            user=user,
            password=password,
            sslmode="require",
            connect_timeout=10,
        )
        conn.close()
        print("  OK — database connection successful")
        return True
    except Exception as exc:
        print(f"  FAIL — {exc}")
        print()
        print("  Fix: Supabase Dashboard → Project Settings → Database")
        print("  Copy the full URI from 'Connection string' → 'Session pooler'")
        print("  If password has @ # % special chars, run: python scripts/encode_database_url.py")
        print("  If project is paused, click 'Restore project' in Supabase dashboard first.")
        return False


def main() -> int:
    print("=== Phase 0 Setup Verification ===\n")
    ok = True

    print(f"SECRET_KEY set: {'yes' if settings.SECRET_KEY and settings.SECRET_KEY != 'change-me' else 'NO'}")
    print(f"GEMINI_API_KEY set: {'yes' if settings.GEMINI_API_KEY else 'NO'}")
    print(f"R2_BUCKET: {settings.R2_BUCKET_NAME}")
    print(f"Redis required: no (Phase 0)\n")

    if not check_database():
        ok = False

    print()
    if ok:
        print("All checks passed. Run: alembic upgrade head && uvicorn app.main:app --reload")
        return 0
    print("Fix the issues above, then re-run this script.")
    return 1


if __name__ == "__main__":
    sys.exit(main())