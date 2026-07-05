#!/usr/bin/env python3
"""
Verify Supabase API connection (Python equivalent of @supabase/server setup).

Run from backend/: python scripts/verify_supabase.py

Note: @supabase/server is Node.js only. This FastAPI backend uses supabase-py instead.
API keys connect to Supabase REST/Auth. Alembic migrations still need DATABASE_URL
(Session pooler URI from Supabase → Database settings).
"""

import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.core.supabase_client import get_supabase_admin, get_supabase_public


def check_jwks() -> bool:
    url = settings.supabase_jwks_url
    print(f"JWKS URL: {url}")
    try:
        r = httpx.get(url, timeout=10)
        if r.status_code == 200 and "keys" in r.json():
            print("  OK — JWKS endpoint reachable")
            return True
        print(f"  FAIL — status {r.status_code}")
        return False
    except Exception as exc:
        print(f"  FAIL — {exc}")
        return False


def check_client(label: str, client) -> bool:
    print(f"\nTesting {label} client...")
    try:
        # Any REST call proves the key + URL work. PGRST205 = connected, table not migrated yet.
        client.table("users").select("id").limit(1).execute()
        print("  OK — query succeeded (users table exists)")
        return True
    except Exception as exc:
        msg = str(exc)
        if "PGRST205" in msg or "Could not find the table" in msg:
            print("  OK — API connected (users table not created yet → run alembic upgrade head)")
            return True
        if "401" in msg or "Invalid API key" in msg:
            print("  FAIL — invalid API key")
            return False
        print(f"  FAIL — {exc}")
        return False


def check_database_url() -> bool:
    if not settings.DATABASE_URL:
        print("\nDATABASE_URL: not set")
        print("  Needed for Alembic migrations. Get Session pooler URI from:")
        print("  Supabase → Project Settings → Database → Connection string → URI")
        return False

    from urllib.parse import urlparse

    import psycopg2
    from urllib.parse import unquote

    parsed = urlparse(settings.DATABASE_URL)
    print(f"\nDATABASE_URL host: {parsed.hostname}:{parsed.port or 5432}")
    try:
        conn = psycopg2.connect(
            host=parsed.hostname,
            port=parsed.port or 5432,
            dbname=(parsed.path or "/postgres").lstrip("/"),
            user=parsed.username,
            password=unquote(parsed.password or ""),
            sslmode="require",
            connect_timeout=10,
        )
        conn.close()
        print("  OK — direct Postgres connection works")
        return True
    except Exception as exc:
        print(f"  FAIL — {exc}")
        print("  API keys work without DATABASE_URL, but migrations need the pooler URI.")
        return False


def main() -> int:
    print("=== Supabase Connection Verification ===\n")
    print(f"SUPABASE_URL: {settings.SUPABASE_URL}")
    print(f"Publishable key: {settings.SUPABASE_PUBLISHABLE_KEY[:20]}...")
    print(f"Secret key: {settings.SUPABASE_SECRET_KEY[:12]}...")

    ok = True
    ok &= check_jwks()
    ok &= check_client("publishable", get_supabase_public())
    ok &= check_client("secret/admin", get_supabase_admin())
    db_ok = check_database_url()

    print()
    if ok:
        print("Supabase API keys: WORKING")
    else:
        print("Supabase API keys: FAILED — check keys in .env")
    if db_ok:
        print("Postgres (DATABASE_URL): WORKING — run: alembic upgrade head")
    elif settings.DATABASE_URL:
        print("Postgres (DATABASE_URL): FAILED — fix Session pooler URI")
    else:
        print("Postgres (DATABASE_URL): not configured")

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())