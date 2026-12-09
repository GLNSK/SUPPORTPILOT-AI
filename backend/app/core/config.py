"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Centralized configuration for SupportPilot AI."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "SupportPilot AI"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "dev-only-insecure-secret-key-replace-in-production-32bytes"
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Database
    database_url: str = f"sqlite+aiosqlite:///{(BASE_DIR / 'data' / 'supportpilot.db').as_posix()}"
    sync_database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'supportpilot.db').as_posix()}"

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    celery_task_always_eager: bool = True

    # Auth & JWT
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    cookie_secure: bool = False
    jwt_algorithm: str = "HS256"

    # AI / LLM Configuration
    llm_provider: str = "deterministic"  # deterministic | gemini | openai | ollama
    llm_model: str = "gemini-2.5-flash"
    llm_api_key: str = ""
    llm_base_url: str = ""
    embedding_provider: str = "local_hash"
    embedding_model: str = "all-MiniLM-L6-v2"
    ai_max_tokens_per_request: int = 1024
    ai_confidence_threshold: float = 0.70

    # Storage
    storage_backend: str = "local"
    local_storage_dir: str = (BASE_DIR / "storage").as_posix()
    max_upload_size_bytes: int = 10 * 1024 * 1024  # 10 MB

    # Billing (Razorpay Sandbox)
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    billing_sandbox_mode: bool = True

    # Email / SMTP
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@supportpilot.local"

    # Runtime AI overrides (Super Admin editable in memory / DB)
    rate_limit_default_per_min: int = 120
    rate_limit_auth_per_min: int = 15
    rate_limit_ai_per_min: int = 30

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    Path(settings.local_storage_dir).mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)
    return settings
