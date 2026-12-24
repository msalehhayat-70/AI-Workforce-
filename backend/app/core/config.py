"""Application settings. Saari settings `.env` ya environment se aati hain (prefix AIW_)."""
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-secret-change-me-before-any-real-use-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AIW_", extra="ignore")

    app_name: str = "AI Virtual Workforce"
    version: str = "0.18.0"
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
    # Worker (python -m app.worker)
    worker_poll_seconds: float = 2.0  # queue khali ho to itni der ruk kar dobara dekho
    worker_lease_seconds: int = 60  # worker mar jaye to itni der baad task koi aur utha sakta hai
    worker_max_attempts: int = 3  # ek task par zyada se zyada itni koshishen
    worker_demo_step_seconds: float = 1.0  # demo handler ke har step ka waqt
    stream_poll_seconds: float = 1.0  # live stream database ko itni der baad dekhti hai
    stream_heartbeat_seconds: float = 15.0  # khamoshi mein ": ping" taake proxy connection na toray
    stream_max_seconds: int = 300  # ek connection zyada se zyada itni der; client Last-Event-ID se dobara jorta hai
    max_streams_per_user: int = 5  # ek user ki ek saath live streams (process ke andar)
    worker_max_parallel_steps: int = 3  # ek task ke itne independent steps ek saath chal sakte hain
    # LLM gateway. Default "fake": koi network/paisa nahi. Asli provider ke liye key, model aur price .env mein dein.
    llm_provider: Literal["fake", "gemini", "anthropic"] = "fake"
    llm_model: str = ""  # fake ke liye khali chalta hai; asli provider ke liye lazmi
    llm_prices: dict[str, tuple[float, float]] = {}  # {"model": [input, output]} USD per million tokens
    llm_timeout_seconds: float = 60.0
    llm_max_attempts: int = 3
    llm_backoff_base_seconds: float = 1.0
    gemini_api_key: SecretStr | None = None  # SecretStr: print/log mein "**********" dikhta hai
    anthropic_api_key: SecretStr | None = None
    # Web search (Research agent). Default "fake": offline namoona data, koi network nahi.
    search_provider: Literal["fake", "tavily"] = "fake"
    tavily_api_key: SecretStr | None = None
    search_timeout_seconds: float = 20.0
    upload_dir: str = "./uploads"  # CSV files yahan rakhi jati hain; api aur worker dono ko ye folder dikhna chahiye
    max_upload_bytes: int = 2_000_000  # ek CSV ki hadd (data/table.py ki MAX_BYTES se barabar)
    max_unattached_files: int = 5  # ek user ki aisi files jo kisi task se juri nahi
    search_results_per_query: int = 5
    # Delivery (Day 17): approve hone ke baad email ya signed webhook. Dono default band; .env mein bharne par hi UI mein dikhte hain.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_from: str | None = None  # jaise "AI Workforce <noreply@yourdomain.com>"
    delivery_webhook_url: str | None = None  # operator set karta hai, user nahi (SSRF se bachao)
    delivery_webhook_secret: SecretStr | None = None  # HMAC key, kam az kam 16 characters
    delivery_allow_insecure_localhost: bool = False  # sirf development: http://localhost webhook
    delivery_lease_seconds: int = 120
    delivery_poll_seconds: float = 2.0

    @property
    def email_enabled(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def webhook_enabled(self) -> bool:
        return bool(self.delivery_webhook_url and self.delivery_webhook_secret and len(self.delivery_webhook_secret.get_secret_value()) >= 16)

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
