"""Application settings loaded from environment variables (prefix MEDOPS_)."""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-insecure-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MEDOPS_", extra="ignore")

    app_name: str = "MedOps AI"
    environment: str = "development"  # development | test | production
    database_url: str = "sqlite:///./medops.db"
    auto_create_tables: bool = True

    jwt_secret: str = DEV_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60

    cors_origins: list[str] = ["http://localhost:3000"]

    # Scheduling rules (UTC for the MVP - see docs/DESIGN_DECISIONS.md)
    clinic_open_hour: int = 9
    clinic_close_hour: int = 17

    # LLM provider: mock | ollama
    llm_provider: str = "mock"
    llm_model: str = "llama3.2"
    llm_embed_model: str = "nomic-embed-text"
    llm_base_url: str = "http://localhost:11434"
    llm_timeout_seconds: float = 60.0

    @model_validator(mode="after")
    def _validate(self) -> "Settings":
        if self.environment == "production" and self.jwt_secret == DEV_SECRET:
            raise ValueError("MEDOPS_JWT_SECRET must be set in production")
        if not 0 <= self.clinic_open_hour < self.clinic_close_hour <= 24:
            raise ValueError("clinic hours must satisfy 0 <= open < close <= 24")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
