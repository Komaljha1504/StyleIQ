"""Application configuration loaded from environment variables (12-factor style)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Runtime -------------------------------------------------------------
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])

    # --- Database / cache ----------------------------------------------------
    database_url: str = "postgresql+psycopg://styleiq:styleiq_dev_password@localhost:5433/styleiq"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    redis_url: str | None = "redis://localhost:6380/0"

    # --- Auth ------------------------------------------------------------------
    auth_provider: Literal["local", "supabase"] = "local"
    jwt_secret: str = "dev-only-change-me-dev-only-change-me"  # noqa: S105 - dev default; startup fails in production
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 60 * 12
    session_cookie_name: str = "styleiq_session"
    cookie_secure: bool = False
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_service_role_key: str | None = None
    supabase_jwt_secret: str | None = None

    # --- Storage ---------------------------------------------------------------
    storage_backend: Literal["local", "supabase"] = "local"
    storage_local_root: Path = BACKEND_ROOT / "data" / "uploads"
    supabase_storage_bucket: str = "wardrobe"
    max_upload_bytes: int = 10 * 1024 * 1024
    max_image_pixels: int = 40_000_000
    max_files_per_upload: int = 12

    # --- Privacy ---------------------------------------------------------------
    body_data_encryption_key: str | None = None  # Fernet key; body measurements disabled if unset

    # --- Computer vision ------------------------------------------------------
    cv_enabled: bool = True
    cv_embedding_backend: Literal["auto", "torch", "onnx"] = "auto"
    cv_model_name: str = "hf-hub:Marqo/marqo-fashionSigLIP"
    cv_detector_model: str = "google/owlvit-base-patch32"
    cv_detector_enabled: bool = True
    # Kept outside the repository (and outside cloud-synced folders) by default: weights are large.
    model_cache_dir: Path = Path.home() / ".cache" / "styleiq"
    cv_low_confidence: float = 0.45
    cv_worker_threads: int = 1
    cv_warmup_on_startup: bool = True

    # --- LLM / assistant -------------------------------------------------------
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 25.0
    assistant_max_tool_steps: int = 4

    # --- External services -----------------------------------------------------
    weather_enabled: bool = True
    weather_timeout_seconds: float = 4.0

    # --- Rate limits (requests per window) -------------------------------------
    rate_limit_auth_per_minute: int = 20
    rate_limit_upload_per_hour: int = 120
    rate_limit_assistant_per_hour: int = 60

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str) and not value.startswith("["):
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    def validate_for_production(self) -> None:
        if self.is_production and self.jwt_secret.startswith("dev-only"):
            raise RuntimeError("JWT_SECRET must be set to a strong secret in production")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_for_production()
    return settings
