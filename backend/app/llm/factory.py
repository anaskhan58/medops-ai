from app.core.config import Settings, get_settings
from app.llm.base import LLMProvider
from app.llm.mock import MockLLMProvider
from app.llm.ollama import OllamaProvider


def get_llm_provider(settings: Settings | None = None) -> LLMProvider:
    s = settings or get_settings()
    match s.llm_provider:
        case "mock":
            return MockLLMProvider()
        case "ollama":
            return OllamaProvider(
                s.llm_base_url, s.llm_model, s.llm_embed_model, s.llm_timeout_seconds
            )
        case other:
            raise ValueError(f"unknown MEDOPS_LLM_PROVIDER {other!r} (expected mock | ollama)")
