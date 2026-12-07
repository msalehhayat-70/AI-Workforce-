"""Application settings. Saari settings `.env` ya environment se aati hain (prefix AIW_)."""
from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-secret-change-me-before-any-real-use-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AIW_", extra="ignore")

    app_name: str = "AI Virtual Workforce"
    version: str = "0.6.0"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    cors_origins: list[str] = ["http://localhost:5173"]
    # Sirf local development ka password (docker-compose.yml se match karta hai). Production mein .env se badlein.
    database_url: str = "postgresql+psycopg://aiw:aiw_dev_password@localhost:5432/aiw"
    # Auth. Production mein jwt_secret lazmi badalna hai (neeche check hai).
    jwt_secret: str = DEV_JWT_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    # Ek user ke ek waqt mein active (na-mukammal) tasks ki had.
    max_active_tasks_per_user: int = 10

    @field_validator("jwt_secret")
    @classmethod
    def _secret_long_enough(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("AIW_JWT_SECRET kam az kam 32 characters ka hona chahiye")
        return v

    @model_validator(mode="after")
    def _no_dev_secret_in_production(self) -> "Settings":
        if self.environment == "production" and self.jwt_secret == DEV_JWT_SECRET:
            raise ValueError("Production mein AIW_JWT_SECRET badalna zaroori hai")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
