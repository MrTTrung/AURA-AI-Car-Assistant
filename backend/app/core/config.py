"""Application settings loaded from environment variables (prefix ``AURA_``).

Secrets (e.g. the database password) must only come from the environment or
``backend/.env`` (git-ignored). Never hardcode them here.
"""

import uuid
from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.ai.local_llm import (
    DEFAULT_BASE_URL,
    MAX_CONTEXT_TOKENS,
    LocalLLMConfigError,
    validate_base_url,
    validate_model_name,
)

APP_NAME = "AURA - AI Car Assistant"
APP_VERSION = "0.1.0"

# Fixed identity of the development principal (development environment only).
DEV_PRINCIPAL_USER_ID = uuid.UUID("00000000-0000-4000-8000-00000000d001")
DEV_PRINCIPAL_DISPLAY_NAME = "Dev Driver"

# AI Brain local models (decision A-21). Switching is manual, via AURA_LLM_MODEL only:
# there is no automatic fallback from one model to the other, and no cloud model.
LLM_PRIMARY_MODEL = "qwen3:4b-instruct"
LLM_BACKUP_MODEL = "gemma3:4b"
ALLOWED_LLM_MODELS: tuple[str, ...] = (LLM_PRIMARY_MODEL, LLM_BACKUP_MODEL)
LLM_TIMEOUT_MIN_S = 1.0
LLM_TIMEOUT_MAX_S = 600.0
# Context window for every AI Brain call. Fixed (not configurable) at the approved 4K limit.
LLM_CONTEXT_TOKENS = MAX_CONTEXT_TOKENS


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

    # Local AI Brain (Ollama on this machine). Validated with the same rules as
    # LocalLLMClient, so the settings can never be looser than the client.
    llm_base_url: str = Field(
        default=DEFAULT_BASE_URL,
        description="Local Ollama server: plain http:// on loopback, no path/query/credentials.",
    )
    llm_model: str = Field(
        default=LLM_PRIMARY_MODEL,
        description="Local model; one of ALLOWED_LLM_MODELS. Changed manually only.",
    )
    llm_timeout: float = Field(
        default=60.0,
        ge=LLM_TIMEOUT_MIN_S,
        le=LLM_TIMEOUT_MAX_S,
        description="Seconds to wait for the local model (1-600).",
    )

    @field_validator("llm_base_url")
    @classmethod
    def _check_llm_base_url(cls, value: str) -> str:
        try:
            return validate_base_url(value)
        except LocalLLMConfigError as exc:
            raise ValueError(str(exc)) from None

    @field_validator("llm_model")
    @classmethod
    def _check_llm_model(cls, value: str) -> str:
        try:
            model = validate_model_name(value)
        except LocalLLMConfigError as exc:
            raise ValueError(str(exc)) from None
        if model not in ALLOWED_LLM_MODELS:
            raise ValueError(f"AURA_LLM_MODEL must be one of: {', '.join(ALLOWED_LLM_MODELS)}.")
        return model

    @property
    def llm_context_tokens(self) -> int:
        """Context window for AI Brain calls: always the fixed 4K limit (not configurable)."""
        return LLM_CONTEXT_TOKENS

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
