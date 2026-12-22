"""Centralized application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime configuration for FinVoice."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "FinVoice"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = True
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    secret_key: str = Field(
        default="finvoice-dev-secret-key-change-in-production-32chars",
        min_length=16,
    )
    access_token_expire_minutes: int = 120
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Database (Neon PostgreSQL pooled URL for runtime; unpooled URL optional for Alembic)
    database_url: str = "sqlite:///./finvoice_dev.db"
    database_url_unpooled: str | None = None
    database_echo: bool = False

    # Redis & Celery (Redis is optional; app falls back to thread-safe in-memory cache)
    redis_url: str = ""
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    rate_limit_per_minute: int = 120

    # LLM Providers (centralized, never hardcoded in agents)
    primary_llm_provider: Literal["openai", "gemini", "local"] = "openai"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_eval_model: str = "gpt-4o-mini"
    google_api_key: str | None = None
    gemini_model: str = "gemini-2.0-flash"
    llm_temperature: float = 0.1
    llm_timeout_seconds: int = 45
    llm_max_retries: int = 2

    # RAG & Storage
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    vector_index_dir: str = "./storage/faiss_index"
    upload_dir: str = "./storage/uploads"
    policy_dir: str = "./storage/policies"
    max_upload_size_mb: int = 15

    # Voice AI & LiveKit
    livekit_url: str = "ws://localhost:7880"
    livekit_api_key: str | None = None
    livekit_api_secret: str | None = None
    stt_provider: Literal["openai", "deepgram", "browser"] = "openai"
    tts_provider: Literal["openai", "elevenlabs", "browser"] = "openai"
    openai_stt_model: str = "whisper-1"
    openai_tts_model: str = "tts-1"
    openai_tts_voice: str = "alloy"

    # Financial Simulators & Policies
    email_provider: Literal["simulator", "smtp"] = "simulator"
    payment_provider: Literal["simulator"] = "simulator"
    auto_approve_limit_inr: float = 0.0
    auto_approve_limit_usd: float = 0.0
    approval_expiry_hours: int = 24

    @field_validator("openai_api_key", "google_api_key", "livekit_api_key", "livekit_api_secret", "database_url_unpooled", mode="before")
    @classmethod
    def _empty_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("database_url", "database_url_unpooled", mode="before")
    @classmethod
    def _normalize_postgres_url(cls, value: str | None) -> str | None:
        if value is None or not isinstance(value, str):
            return value
        url = value.strip()
        if not url:
            return url
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        if "neon.tech" in url and "sslmode=" not in url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}sslmode=require"
        return url

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> "Settings":
        if self.app_env == "production":
            if self.secret_key == "finvoice-dev-secret-key-change-in-production-32chars":
                raise ValueError(
                    "SECRET_KEY must be overridden with a strong random secret when APP_ENV=production."
                )
            if "*" in self.cors_origin_list:
                raise ValueError(
                    "CORS_ORIGINS cannot contain '*' when APP_ENV=production."
                )
            if self.database_url.startswith("sqlite"):
                raise ValueError(
                    "DATABASE_URL cannot use SQLite when APP_ENV=production. Provide a Neon/PostgreSQL URL."
                )
        return self

    @property
    def alembic_database_url(self) -> str:
        """Prefer Neon direct/unpooled connection for Alembic migrations when configured."""
        return self.database_url_unpooled or self.database_url

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    def ensure_storage_dirs(self) -> None:
        for directory in (self.vector_index_dir, self.upload_dir, self.policy_dir):
            Path(directory).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_storage_dirs()
    return settings
