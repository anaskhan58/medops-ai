"""Any server that speaks the OpenAI-compatible HTTP API (`/chat/completions`, `/embeddings`).

That covers hosted APIs (configure MEDOPS_LLM_BASE_URL + MEDOPS_LLM_API_KEY) and local
servers such as Ollama's own `/v1` endpoint, vLLM or LM Studio. Plain httpx, no vendor SDK.

Data-egress warning: with a hosted endpoint, document text and staff messages leave the
machine. Real patient data would need a provider agreement (e.g. a BAA/DPA) first; this
project uses synthetic data only. Rules-first design keeps the number of calls low.
"""

import json

import httpx

from app.llm.base import ChatMessage, LLMProvider, LLMProviderError


class OpenAICompatibleProvider(LLMProvider):
    name = "openai"

    def __init__(
        self,
        base_url: str,
        model: str,
        embed_model: str,
        timeout: float,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,  # tests inject a mock transport
    ) -> None:
        self.model = model
        self.embed_model = embed_model
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"), timeout=timeout, headers=headers, transport=transport
        )

    @property
    def chat_model_id(self) -> str:
        return f"openai-compatible:{self.model}"

    @property
    def embedding_model_id(self) -> str:
        return f"openai-compatible:{self.embed_model}"

    @property
    def supports_structured_output(self) -> bool:
        return True

    def _messages(self, messages: list[ChatMessage]) -> list[dict]:
        return [{"role": m.role, "content": m.content} for m in messages]

    def complete(self, messages: list[ChatMessage], *, temperature: float = 0.0) -> str:
        body = {
            "model": self.model,
            "messages": self._messages(messages),
            "temperature": temperature,
        }
        return self._content(self._post("/chat/completions", body))

    def complete_json(self, messages: list[ChatMessage], schema: dict) -> dict:
        """`response_format: json_schema` - constrained output where the server supports it.
        The caller validates with Pydantic either way."""
        body = {
            "model": self.model,
            "messages": self._messages(messages),
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema.get("title", "output"), "schema": schema},
            },
        }
        content = self._content(self._post("/chat/completions", body))
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LLMProviderError(f"model returned invalid JSON: {content!r:.200}") from exc
        if not isinstance(parsed, dict):
            raise LLMProviderError("model returned JSON that is not an object")
        return parsed

    def embed(self, texts: list[str]) -> list[list[float]]:
        data = self._post("/embeddings", {"model": self.embed_model, "input": texts})
        try:
            rows = sorted(data["data"], key=lambda r: r["index"])
            return [r["embedding"] for r in rows]
        except (KeyError, TypeError) as exc:
            raise LLMProviderError(f"unexpected embeddings response: {data!r:.200}") from exc

    @staticmethod
    def _content(data: dict) -> str:
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMProviderError(f"unexpected chat response: {data!r:.200}") from exc

    def _post(self, path: str, body: dict) -> dict:
        try:
            resp = self._client.post(path, json=body)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as exc:
            # Never include the request (it carries the API key header) in the error.
            raise LLMProviderError(f"{path} returned HTTP {exc.response.status_code}") from None
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"request to {path} failed: {type(exc).__name__}") from None
