from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Deribit Price Tracker"
    database_url: str = (
        "postgresql+asyncpg://deribit:deribit@localhost:5432/deribit_prices"
    )
    redis_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    deribit_api_url: str = "https://www.deribit.com/api/v2"
    deribit_timeout_seconds: float = 10.0
    api_prefix: str = "/api/v1"
