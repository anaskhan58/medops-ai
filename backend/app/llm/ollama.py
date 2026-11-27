import json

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

    @property
    def supports_structured_output(self) -> bool:
        return True

    def complete_json(self, messages: list[ChatMessage], schema: dict) -> dict:
        """Ollama `format=<JSON schema>`: decoding is constrained to the schema, which is far
        more reliable with small models than native tool-calling."""
        body = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "format": schema,
            "options": {"temperature": 0},
        }
        data = self._post("/api/chat", body)
        try:
            parsed = json.loads(data["message"]["content"])
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise LLMProviderError(f"Ollama returned invalid JSON: {data!r:.200}") from exc
        if not isinstance(parsed, dict):
            raise LLMProviderError("Ollama returned JSON that is not an object")
        return parsed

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
