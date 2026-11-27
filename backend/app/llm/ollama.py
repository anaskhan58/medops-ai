import httpx

from app.llm.base import ChatMessage, LLMProvider, LLMProviderError


class OllamaProvider(LLMProvider):
    """Local models through the Ollama HTTP API (no paid calls, data stays on the machine)."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, embed_model: str, timeout: float) -> None:
        self.model = model
        self.embed_model = embed_model
        self._client = httpx.Client(base_url=base_url, timeout=timeout)

    @property
    def chat_model_id(self) -> str:
        return f"ollama:{self.model}"

    @property
    def embedding_model_id(self) -> str:
        return f"ollama:{self.embed_model}"

    def complete(self, messages: list[ChatMessage], *, temperature: float = 0.0) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {"temperature": temperature},
        }
        data = self._post("/api/chat", body)
        try:
            return data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMProviderError(f"unexpected Ollama chat response: {data!r:.200}") from exc

    def embed(self, texts: list[str]) -> list[list[float]]:
        data = self._post("/api/embed", {"model": self.embed_model, "input": texts})
        try:
            return data["embeddings"]
        except (KeyError, TypeError) as exc:
            raise LLMProviderError(f"unexpected Ollama embed response: {data!r:.200}") from exc

    def _post(self, path: str, body: dict) -> dict:
        try:
            resp = self._client.post(path, json=body)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Ollama request to {path} failed: {exc}") from exc
