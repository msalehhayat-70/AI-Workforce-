
"""Application settings. All settings come from .env or environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


DEV_JWT_SECRET = "development-only-secret-change-before-production-123456"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="AIW_",
        extra="ignore",
    )

    app_name: str = "AI Virtual Workforce"
    version: str = "0.3.0"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:5173"]

    database_url: str = "postgresql+psycopg://aiw:aiw_dev_password@localhost:5432/aiw"

    jwt_secret: str = DEV_JWT_SECRET
    access_token_minutes: int = 15

    @model_validator(mode="after")
    def validate_jwt_secret(self):
        if len(self.jwt_secret) < 32:
            raise ValueError("JWT secret must be at least 32 characters")

        if self.environment == "production" and self.jwt_secret == DEV_JWT_SECRET:
            raise ValueError("Production must use a custom JWT secret")

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
