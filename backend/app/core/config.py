from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "postgresql+asyncpg://ticketflow:ticketflow_local@localhost:5432/ticketflow"
    allowed_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ]
    cookie_secure: bool = False
    hold_seconds: int = Field(default=300, ge=10, le=1800)
    session_hours: int = Field(default=168, ge=1, le=720)


@lru_cache
def get_settings() -> Settings:
    return Settings()
