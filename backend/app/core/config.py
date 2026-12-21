"""Application configuration powered by Pydantic Settings."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = Field(default="TriageFlow API")
    app_env: str = Field(default="development")
    api_v1_prefix: str = Field(default="/api/v1")
    allowed_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000")

    # Supabase / Storage Backend
    storage_backend: Literal["supabase", "memory"] = Field(default="supabase")
    supabase_url: str = Field(default="")
    supabase_service_role_key: str = Field(default="")

    # Embeddings / Google GenAI
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")
    embedding_provider: Literal["gemini", "mock"] = Field(default="gemini")
    triage_provider: Literal["gemini", "mock"] = Field(default="gemini")
    embedding_model: str = Field(default="gemini-embedding-001")
    embedding_dimensions: int = Field(default=768, ge=1)

    # Knowledge Base Chunking & Triage Policy Thresholds
    chunk_size_words: int = Field(default=500, ge=1)
    chunk_overlap_words: int = Field(default=80, ge=0)
    triage_confidence_threshold: float = Field(default=0.80, ge=0.0, le=1.0)
    kb_similarity_threshold: float = Field(default=0.72, ge=0.0, le=1.0)

    # Webhooks & Outbound Actions
    webhook_api_key: str = Field(default="dev-webhook-key")
    default_outbound_webhook_url: str | None = Field(default=None)

    # Optional SMTP Configuration (gracefully skipped when smtp_host is empty)
    smtp_host: str | None = Field(default=None)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str | None = Field(default=None)
    smtp_password: str | None = Field(default=None)
    smtp_from: str | None = Field(default=None)

    # Public Sandbox Rate Limiting (0 disables rate limiting)
    rate_limit_per_hour: int = Field(default=20, ge=0)

    @field_validator(
        "default_outbound_webhook_url",
        "smtp_host",
        "smtp_user",
        "smtp_password",
        "smtp_from",
        mode="before",
    )
    @classmethod
    def empty_str_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def cors_origins(self) -> list[str]:
        """Parse `ALLOWED_ORIGINS` from a JSON list or comma-separated string, stripping slashes."""
        raw = self.allowed_origins.strip()
        if not raw:
            return []

        items: list[str]
        if raw.startswith("["):
            parsed = json.loads(raw)
            items = [str(origin) for origin in parsed] if isinstance(parsed, list) else []
        else:
            items = raw.split(",")

        normalized: list[str] = []
        for origin in items:
            cleaned = origin.strip()
            if not cleaned:
                continue
            if cleaned != "*":
                cleaned = cleaned.rstrip("/")
            if cleaned and cleaned not in normalized:
                normalized.append(cleaned)
        return normalized


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings singleton."""
    return Settings()
