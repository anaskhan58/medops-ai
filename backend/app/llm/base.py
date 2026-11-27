from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


class LLMProviderError(RuntimeError):
    """Raised when the underlying model call fails (network, timeout, bad response)."""


class LLMProvider(ABC):
    """Strategy interface: swap mock / Ollama / hosted APIs via configuration."""

    name: str

    @property
    @abstractmethod
    def chat_model_id(self) -> str:
        """Identifies the generation model, shown with every answer."""

    @property
    @abstractmethod
    def embedding_model_id(self) -> str:
        """Identifies the embedding space. Vectors from different ids must never be compared."""

    @abstractmethod
    def complete(self, messages: list[ChatMessage], *, temperature: float = 0.0) -> str: ...

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]: ...
