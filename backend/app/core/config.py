"""Application settings loaded from environment variables (prefix ``AURA_``).

Secrets (e.g. the database password) must only come from the environment or
``backend/.env`` (git-ignored). Never hardcode them here.
"""

import uuid
from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_NAME = "AURA - AI Car Assistant"
APP_VERSION = "0.1.0"

# Fixed identity of the development principal (development environment only).
DEV_PRINCIPAL_USER_ID = uuid.UUID("00000000-0000-4000-8000-00000000d001")
DEV_PRINCIPAL_DISPLAY_NAME = "Dev Driver"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AURA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # Never echo config values (may include DB password) in validation errors.
        hide_input_in_errors=True,
    )

    env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        description="Comma-separated list of allowed browser origins.",
    )
    database_url: str | None = None
    default_timezone: str = "Asia/Ho_Chi_Minh"
    dev_principal_enabled: bool = Field(
        default=False,
        description="Authenticate every request as a fixed dev user. Development only.",
    )

    @model_validator(mode="after")
    def _forbid_dev_principal_outside_development(self) -> Self:
        # Refuse to build settings (=> refuse to start) on unsafe configuration.
        if self.dev_principal_enabled and self.env != "development":
            raise ValueError(
                "AURA_DEV_PRINCIPAL_ENABLED=true is only allowed when AURA_ENV=development."
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if self.env == "production" and "*" in origins:
            raise ValueError("Wildcard CORS origin is not allowed in production.")
        return origins

    @property
    def database_configured(self) -> bool:
        return bool(self.database_url and self.database_url.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
