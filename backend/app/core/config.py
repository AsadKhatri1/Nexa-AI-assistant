from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Nexa API"
    environment: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Database
    database_url: str = "postgresql+asyncpg://nexa:nexa_dev_password@localhost:5432/nexa"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # OpenRouter AI
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openai/gpt-4o-mini"
    openrouter_site_url: str = "http://localhost:3000"
    openrouter_app_name: str = "Nexa AI Assistant"
    ai_max_tool_iterations: int = 8
    ai_temperature: float = 0.2

    # Voice transcription fallback
    transcription_api_url: str = "https://api.openai.com/v1/audio/transcriptions"
    transcription_api_key: str = ""
    transcription_model: str = "whisper-1"

    # Security / JWT
    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-production-32-bytes"
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # Rate Limiting
    rate_limit_requests_per_minute: int = 120
    auth_rate_limit_per_minute: int = 20
    assistant_rate_limit_per_minute: int = 40
    rate_limit_enabled: bool = True

    # Web Push (VAPID)
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_claims_email: str = "mailto:notifications@nexa.app"

    # SMTP Email
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "notifications@nexa.app"
    smtp_use_tls: bool = True

    # CORS
    frontend_url: str = "http://localhost:3000"
    cors_origins: str = ""

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return value.replace("postgres://", "postgresql+asyncpg://", 1)
            if value.startswith("postgresql://") and "+asyncpg" not in value:
                return value.replace("postgresql://", "postgresql+asyncpg://", 1)
        return value

    @property
    def allowed_origins(self) -> List[str]:
        origins = [self.frontend_url.rstrip("/")]
        if self.cors_origins:
            for item in self.cors_origins.split(","):
                cleaned = item.strip().rstrip("/")
                if cleaned and cleaned not in origins:
                    origins.append(cleaned)
        if self.environment == "development":
            for dev_origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
                if dev_origin not in origins:
                    origins.append(dev_origin)
        return origins

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from_email)

    @property
    def vapid_configured(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
