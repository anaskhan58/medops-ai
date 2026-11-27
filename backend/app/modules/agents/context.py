"""Run-scoped dependencies for the agent graph, plus small shared helpers."""

import time
from dataclasses import dataclass, field
from datetime import date, datetime

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.llm.base import ChatMessage, LLMProvider, LLMProviderError
from app.modules.agents.schemas import AgentStatus, DataTable, Option
from app.modules.assistant.schemas import Source
from app.modules.identity.models import User


class CountingLLM(LLMProvider):
    """Delegates to the real provider and counts calls (reported per request)."""

    def __init__(self, inner: LLMProvider) -> None:
        self.inner = inner
        self.name = inner.name
        self.calls = 0

    @property
    def chat_model_id(self) -> str:
        return self.inner.chat_model_id

    @property
    def embedding_model_id(self) -> str:
        return self.inner.embedding_model_id

    @property
    def supports_structured_output(self) -> bool:
        return self.inner.supports_structured_output

    def complete(self, messages, *, temperature=0.0):
        self.calls += 1
        return self.inner.complete(messages, temperature=temperature)

    def complete_json(self, messages, schema):
        self.calls += 1
        return self.inner.complete_json(messages, schema)

    def embed(self, texts):
        self.calls += 1
        return self.inner.embed(texts)


@dataclass
class AgentContext:
    """Injected into every graph node via LangGraph's Runtime (never serialised)."""

    db: Session
    llm: CountingLLM
    user: User
    now: datetime

    @property
    def today(self) -> date:
        return self.now.date()


@dataclass
class Outcome:
    """What a specialist agent produced; the service turns it into an AgentResponse."""

    status: AgentStatus
    reply: str
    options: list[Option] = field(default_factory=list)
    table: DataTable | None = None
    sources: list[Source] = field(default_factory=list)
    proposal: object | None = None  # AgentProposal ORM row


def step(node: str, detail: str, started: float) -> dict:
    return {
        "node": node,
        "detail": detail,
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }


def ask_structured[T: BaseModel](
    llm: LLMProvider, instruction: str, message: str, model: type[T]
) -> T | None:
    """One schema-constrained LLM call, validated with Pydantic.

    Returns None when the provider can't do structured output, the call fails, or the
    output doesn't validate - callers then fall back to rules or ask the user.
    """
    if not llm.supports_structured_output:
        return None
    try:
        raw = llm.complete_json(
            [ChatMessage("system", instruction), ChatMessage("user", message)],
            model.model_json_schema(),
        )
        return model.model_validate(raw)
    except (LLMProviderError, ValidationError, NotImplementedError):
        return None
