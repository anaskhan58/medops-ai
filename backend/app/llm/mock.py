import hashlib
import math
import re

from app.llm.base import ChatMessage, LLMProvider

_TOKEN = re.compile(r"[a-z0-9]+")


class MockLLMProvider(LLMProvider):
    """Deterministic, offline provider for tests and demos without API costs.

    - complete(): echoes a stable summary of the last user message.
    - embed(): feature hashing of lowercase word tokens into a fixed-size,
      L2-normalised vector. Texts sharing words get high cosine similarity,
      which is enough to exercise retrieval logic in tests.
    """

    name = "mock"

    def __init__(self, dimensions: int = 256) -> None:
        self.dimensions = dimensions

    def complete(self, messages: list[ChatMessage], *, temperature: float = 0.0) -> str:
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        return f"[mock-llm] {last_user[:200]}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        for token in _TOKEN.findall(text.lower()):
            digest = hashlib.sha256(token.encode()).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else vec
