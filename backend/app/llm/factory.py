from functools import lru_cache

from app.core.config import Settings, get_settings
from app.llm.base import LLMProvider
from app.llm.mock import MockLLMProvider
from app.llm.ollama import OllamaProvider
from app.llm.openai_compat import OpenAICompatibleProvider


def get_llm_provider(settings: Settings | None = None) -> LLMProvider:
    s = settings or get_settings()
    match s.llm_provider:
        case "mock":
            return MockLLMProvider(dimensions=s.embedding_dimensions)
        case "ollama":
            return OllamaProvider(
                s.llm_base_url, s.llm_model, s.llm_embed_model, s.llm_timeout_seconds
            )
        case "openai":
            key = s.llm_api_key.get_secret_value() if s.llm_api_key else None
            return OpenAICompatibleProvider(
                s.llm_base_url, s.llm_model, s.llm_embed_model, s.llm_timeout_seconds, api_key=key
            )
        case other:
            raise ValueError(
                f"unknown MEDOPS_LLM_PROVIDER {other!r} (expected mock | ollama | openai)"
            )


@lru_cache
def _default_provider() -> LLMProvider:
    return get_llm_provider()


def get_llm() -> LLMProvider:
    """FastAPI dependency (tests override it). One provider instance per process,
    so the Ollama HTTP client and its connection pool are reused."""
    return _default_provider()
