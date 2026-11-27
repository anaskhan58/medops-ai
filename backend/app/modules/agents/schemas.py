import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.agents.models import ProposalStatus
from app.modules.assistant.schemas import Source

AgentIntent = Literal["book", "availability", "analytics", "knowledge", "unsupported", "refused"]
AgentStatus = Literal[
    "answered", "needs_confirmation", "needs_clarification", "refused", "no_answer"
]


class AgentRequest(BaseModel):
    message: str = Field(min_length=2, max_length=500)


class Option(BaseModel):
    """A suggested follow-up the UI can send as the next message with one click."""

    label: str
    message: str


class DataTable(BaseModel):
    columns: list[str]
    rows: list[list[str]]


class TraceStep(BaseModel):
    node: str
    detail: str
    duration_ms: int


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    summary: str
    status: ProposalStatus
    expires_at: datetime
    appointment_id: uuid.UUID | None
    error: str | None


class AgentResponse(BaseModel):
    run_id: uuid.UUID
    intent: AgentIntent
    route_source: Literal["guardrail", "rules", "llm", "default"]
    status: AgentStatus
    reply: str
    proposal: ProposalOut | None = None
    options: list[Option] = []
    table: DataTable | None = None
    sources: list[Source] = []
    trace: list[TraceStep]
    llm_calls: int  # how many model calls this request needed (cost/latency signal)
    latency_ms: int
