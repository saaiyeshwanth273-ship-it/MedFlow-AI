"""Central environment-driven configuration with fail-fast production guards."""

from __future__ import annotations

import secrets
from datetime import date
from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_MIN_SECRET_LENGTH = 32
_PLACEHOLDER_PREFIXES = ("replace-with", "changeme", "secret", "example", "test-secret")
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(48)


class Settings(BaseSettings):
    """Typed runtime settings loaded strictly from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "production"] = "development"
    jwt_secret_key: str = Field(default="")
    jwt_issuer: str = "medflow-ai"
    jwt_audience: str = "medflow-ai-web"
    jwt_access_ttl_minutes: int = Field(default=30, ge=5, le=240)

    database_url: str = "sqlite:///./data/medflow.db"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: str = ""
    cookie_secure: bool = False
    cookie_access_name: str = "medflow_access"
    cookie_csrf_name: str = "medflow_csrf"
    csrf_header_name: str = "X-CSRF-Token"

    global_rate_limit_per_min: int = Field(default=180, ge=10, le=10000)
    login_max_attempts: int = Field(default=5, ge=2, le=50)
    login_username_max_attempts: int = Field(default=15, ge=3, le=200)
    login_lockout_seconds: int = Field(default=300, ge=10, le=86400)
    login_ip_max_attempts_per_min: int = Field(default=20, ge=5, le=500)
    max_request_body_bytes: int = Field(default=1_048_576, ge=1024, le=10_485_760)

    seed_value: int = 42
    simulation_as_of_date: date = date(2026, 6, 30)

    @model_validator(mode="after")
    def validate_security_posture(self) -> Settings:
        """Fail fast on weak/missing secrets in production; auto-harden prod cookies."""
        raw_secret = self.jwt_secret_key.strip()
        is_placeholder = any(raw_secret.lower().startswith(p) for p in _PLACEHOLDER_PREFIXES)

        if self.app_env == "production":
            if len(raw_secret) < _MIN_SECRET_LENGTH or is_placeholder:
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a random value of at least 32 characters "
                    "when APP_ENV=production."
                )
            self.cookie_secure = True
        elif len(raw_secret) < _MIN_SECRET_LENGTH or is_placeholder:
            # Development fallback: per-process ephemeral key (never hardcoded in source).
            self.jwt_secret_key = _EPHEMERAL_DEV_SECRET

        return self

    @property
    def cors_origin_list(self) -> list[str]:
        """Return validated CORS origins (empty in production for strict single-origin)."""
        raw = self.cors_origins.strip()
        if not raw:
            if self.app_env == "production":
                return []
            return [
                "http://127.0.0.1:8000",
                "http://localhost:8000",
                "http://127.0.0.1:5173",
                "http://localhost:5173",
            ]
        origins = [item.strip() for item in raw.split(",") if item.strip()]
        if "*" in origins:
            raise ValueError("Wildcard '*' is forbidden in CORS_ORIGINS with credentialed cookies.")
        return origins

    @property
    def docs_enabled(self) -> bool:
        """Disable interactive OpenAPI docs outside development to shrink attack surface."""
        return self.app_env == "development"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime Settings instance."""
    return Settings()
