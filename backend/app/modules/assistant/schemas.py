import uuid
from typing import Literal

from pydantic import BaseModel, Field

AnswerStatus = Literal["answered", "no_answer", "refused_clinical", "refused_emergency"]


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class Source(BaseModel):
    n: int  # the [n] used in the answer
    document_slug: str
    document_title: str
    heading: str
    snippet: str
    score: float  # cosine similarity
    cited: bool  # did the answer actually cite this passage?


class AskResponse(BaseModel):
    query_id: uuid.UUID
    status: AnswerStatus
    answer: str
    grounded: bool  # answered AND cites at least one real passage
    sources: list[Source]
    model: str | None  # generation model; None when no model was called
    retrieval_top_score: float | None
    min_score: float | None
    latency_ms: int
