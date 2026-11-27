"""Application settings loaded from environment variables (prefix MEDOPS_)."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-insecure-secret-change-me"
# Hosts where plain HTTP to the model server is acceptable (same machine / compose network).
LOCAL_LLM_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal", "ollama"}
_BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MEDOPS_", extra="ignore")

    app_name: str = "MedOps AI"
    environment: str = "development"  # development | test | production
    # Default = the docker-compose Postgres (local-only dev credentials).
    # 127.0.0.1, not "localhost": on Windows "localhost" tries IPv6 ::1 first, which
    # stalls because the container is published on IPv4 only (learning/MISTAKES.md M-006).
    # SQLite also works: MEDOPS_DATABASE_URL=sqlite:///./medops.db
    database_url: str = "postgresql+psycopg://medops:medops@127.0.0.1:5433/medops"
    db_connect_timeout_seconds: int = 5

    jwt_secret: str = DEV_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60

    cors_origins: list[str] = ["http://localhost:3000"]
    # Send Strict-Transport-Security. Enable only when the API is served over HTTPS.
    hsts_enabled: bool = False
    log_level: str = "INFO"

    # Scheduling rules (UTC for the MVP - see docs/DESIGN_DECISIONS.md)
    clinic_open_hour: int = 9
    clinic_close_hour: int = 17

    # LLM provider: mock | ollama | openai (any OpenAI-compatible endpoint, hosted or local)
    llm_provider: str = "mock"
    llm_model: str = "llama3.2"
    llm_embed_model: str = "nomic-embed-text"
    llm_base_url: str = "http://localhost:11434"
    llm_timeout_seconds: float = 60.0
    llm_api_key: SecretStr | None = None  # only for hosted OpenAI-compatible endpoints

    # Abuse protection (in-process; see docs/SECURITY.md for the multi-instance caveat)
    rate_limit_enabled: bool = True
    login_attempts_per_minute: int = 10  # per email address (per-IP limits belong at the edge)
    ai_requests_per_minute: int = 30  # per user, for /assistant/ask and /agents/chat

    # Retrieval-augmented admin assistant (Milestone 4)
    knowledge_dir: str = str(_BACKEND_DIR / "knowledge_base")
    embedding_dimensions: int = 768  # nomic-embed-text size; the mock matches it
    rag_top_k: int = 4
    # Minimum cosine similarity for a passage to count as relevant. None = use the
    # per-provider value calibrated by scripts/eval_rag.py (see DEFAULT_MIN_SCORE).
    rag_min_score: float | None = None

    @model_validator(mode="after")
    def _validate(self) -> "Settings":
        if self.environment == "production" and (
            self.jwt_secret == DEV_SECRET or len(self.jwt_secret) < 32
        ):
            raise ValueError("MEDOPS_JWT_SECRET must be set (32+ characters) in production")
        url = urlparse(self.llm_base_url)
        if self.llm_provider in ("ollama", "openai") and url.scheme == "http":
            if url.hostname not in LOCAL_LLM_HOSTS:
                # Prompts contain operational data: never send them over plain HTTP to
                # another machine.
                raise ValueError("MEDOPS_LLM_BASE_URL must use https for a remote model server")
        if not 0 <= self.clinic_open_hour < self.clinic_close_hour <= 24:
            raise ValueError("clinic hours must satisfy 0 <= open < close <= 24")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
