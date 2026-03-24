from __future__ import annotations

import functools

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    API_KEY: str

    DATABASE_URL: str

    RABBIT_URL: str = "amqp://guest:guest@localhost:5672/"

    OUTBOX_POLL_INTERVAL_SECONDS: float = 1.0
    OUTBOX_BATCH_SIZE: int = 50
    OUTBOX_PUBLISH_MAX_ATTEMPTS: int = 3
    OUTBOX_RETRY_BASE_DELAY_SECONDS: float = 1.0
    OUTBOX_LOCK_LEASE_SECONDS: float = 30.0

    WEBHOOK_TIMEOUT_SECONDS: float = 5.0


@functools.lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

