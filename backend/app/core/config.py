"""Application settings loaded from environment variables (prefix ``AURA_``).

Secrets (e.g. the database password) must only come from the environment or
``backend/.env`` (git-ignored). Never hardcode them here.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_NAME = "AURA - AI Car Assistant"
APP_VERSION = "0.1.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AURA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        description="Comma-separated list of allowed browser origins.",
    )
    database_url: str | None = None
    default_timezone: str = "Asia/Ho_Chi_Minh"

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
