from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "sqlite:///./jobradar.db"
    telegram_bot_token: str | None = None
    openai_api_key: str | None = None
    openai_model: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None
    paystack_secret_key: str | None = None
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    scan_interval_minutes: int = 120
    digest_hour_utc: int = 7
    instant_match_threshold: int = 85
    max_jobs_per_source: int = 250
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
