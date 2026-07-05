"""Python equivalent of @supabase/server for FastAPI (server-side admin client)."""

from functools import lru_cache

from supabase import Client, create_client

from app.core.config import settings


@lru_cache
def get_supabase_admin() -> Client:
    """Service/secret key client — server-side only, bypasses RLS."""
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SECRET_KEY)


@lru_cache
def get_supabase_public() -> Client:
    """Publishable key client — same as frontend would use."""
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_PUBLISHABLE_KEY)