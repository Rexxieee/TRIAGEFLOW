"""Supabase client singleton management."""

from __future__ import annotations

from supabase import Client, create_client

from app.core.config import Settings, get_settings

_supabase_client: Client | None = None


def get_supabase_client(settings: Settings | None = None) -> Client:
    """Return a lazily initialized Supabase client singleton."""
    global _supabase_client

    if _supabase_client is not None:
        return _supabase_client

    cfg = settings or get_settings()
    if not cfg.supabase_url or not cfg.supabase_service_role_key:
        raise RuntimeError(
            "Supabase credentials are not configured. Set SUPABASE_URL and "
            "SUPABASE_SERVICE_ROLE_KEY in your environment or backend/.env."
        )

    _supabase_client = create_client(cfg.supabase_url, cfg.supabase_service_role_key)
    return _supabase_client


def reset_supabase_client() -> None:
    """Reset the cached Supabase client singleton (primarily for tests)."""
    global _supabase_client
    _supabase_client = None
