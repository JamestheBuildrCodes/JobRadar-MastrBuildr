from functools import lru_cache
from typing import Optional
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-insecure-change-me-dev-insecure-change-me"

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    env: str = "development"
    secret_key: str = DEV_SECRET
    database_url: str = "postgresql+psycopg://jf:jf@localhost:5432/jobfindr"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:3000"
    frontend_url: str = "http://localhost:3000"
    access_token_minutes: int = 20
    refresh_token_days: int = 30
    cookie_secure: bool = False
    require_verified_email: bool = False
    rate_limit_enabled: bool = True
    # storage
    storage_backend: str = "local"  # local | s3
    storage_local_path: str = "./var/storage"
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = ""
    max_upload_bytes: int = 5 * 1024 * 1024
    clamav_host: str = ""
    clamav_port: int = 3310
    clamav_timeout_seconds: float = 10.0
    # mail
    mail_backend: str = "console"  # console | smtp | memory
    mail_from: str = "Job Findr <no-reply@example.invalid>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    # AI (provider adapters; "none" uses deterministic heuristics only)
    ai_provider: str = "none"  # none | anthropic | openai_compatible
    ai_api_key: str = ""
    ai_model: str = ""
    ai_base_url: str = ""
    # Telegram (ingestion needs user-authorised MTProto credentials; notifications use a bot token)
    telegram_api_id: Optional[int] = None
    telegram_api_hash: str = ""
    telegram_session: str = ""
    telegram_bot_token: str = ""
    # workers
    celery_task_always_eager: bool = False
    fetch_user_agent: str = "JobFindrBot/1.0 (+https://example.invalid/bot)"
    fetch_delay_seconds: float = 1.0
    fetch_max_bytes: int = 2_000_000
    scan_min_interval_minutes: int = 15
    source_error_threshold: int = 5
    raw_item_retention_days: int = 90
    allow_private_fetch: bool = False  # development only: lets scans reach localhost/LAN feeds. Forced off in production.
    retry_base_seconds: int = 60

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def _prod_checks(self):
        if self.env == "production":
            if self.secret_key == DEV_SECRET or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be set to a random value of 32+ characters in production")
            self.cookie_secure = True
            self.allow_private_fetch = False
            if not self.rate_limit_enabled:
                raise ValueError("RATE_LIMIT_ENABLED must remain true in production")
            if not self.require_verified_email:
                raise ValueError("REQUIRE_VERIFIED_EMAIL must be true in production")
            if "*" in self.cors_list:
                raise ValueError("CORS_ORIGINS must not contain a wildcard in production")
            if not self.clamav_host:
                raise ValueError("Production requires a configured ClamAV daemon (CLAMAV_HOST).")
            if self.mail_backend != "smtp" or not self.smtp_host or "example.invalid" in self.mail_from:
                raise ValueError("Production requires a configured SMTP mail backend and a real MAIL_FROM address")
            if not self.frontend_url.startswith("https://"):
                raise ValueError("FRONTEND_URL must use HTTPS in production")
            if not self.fetch_user_agent.startswith("JobFindrBot/") or "example.invalid" in self.fetch_user_agent:
                raise ValueError("Set FETCH_USER_AGENT to identify Job Findr with a real contact URL")
        return self

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
