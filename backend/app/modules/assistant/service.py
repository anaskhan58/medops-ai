"""RAG pipeline: guard -> embed -> retrieve -> threshold -> generate -> verify -> audit."""

import time
import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ServiceUnavailableError
from app.core.events import DomainEvent, event_bus
from app.llm.base import LLMProvider, LLMProviderError
from app.modules.assistant.guardrails import (
    CLINICAL_MESSAGE,
    EMERGENCY_MESSAGE,
    answer_looks_clinical,
    classify_question,
)
from app.modules.assistant.prompts import NOT_FOUND, build_messages, extract_citations
from app.modules.assistant.schemas import AnswerStatus, AskResponse, Source
from app.modules.identity.models import User
from app.modules.knowledge.service import RetrievedChunk, search

# Cosine-similarity floor for "this passage is relevant", per embedding provider.
# Calibrated with scripts/eval_rag.py on evals/rag_eval.json (2026-11-27, docs/TESTING.md):
#   mock   (lexical):          answerable top scores >= 0.204, out-of-scope <= 0.380
#   ollama (nomic-embed-text): answerable top scores >= 0.668, out-of-scope <= 0.676
# Both chosen to keep every answerable question (recall first); the model's own
# "couldn't find that" reply is the second line of defence for what slips through.
# Scores are not comparable across embedding models, hence one value per provider.
DEFAULT_MIN_SCORE: dict[str, float] = {"mock": 0.20, "ollama": 0.65}

NO_ANSWER_MESSAGE = (
    "I couldn't find that in the clinic's administrative documents. "
    "Please check with the front-desk supervisor."
)


def min_score_for(llm: LLMProvider) -> float:
    configured = get_settings().rag_min_score
    return configured if configured is not None else DEFAULT_MIN_SCORE.get(llm.name, 0.5)


def _sources(passages: list[RetrievedChunk], cited: list[int]) -> list[Source]:
    return [
        Source(
            n=n,
            document_slug=p.document_slug,
            document_title=p.document_title,
            heading=p.heading,
            snippet=p.content[:300],
            score=round(p.score, 4),
            cited=n in cited,
        )
        for n, p in enumerate(passages, start=1)
    ]


def ask(db: Session, question: str, llm: LLMProvider, actor: User) -> AskResponse:
    started = time.perf_counter()
    query_id = uuid.uuid4()
    threshold = min_score_for(llm)

    def finish(
        status: AnswerStatus,
        answer: str,
        passages: list[RetrievedChunk] | None = None,
        cited: list[int] | None = None,
        model: str | None = None,
        top_score: float | None = None,
    ) -> AskResponse:
        response = AskResponse(
            query_id=query_id,
            status=status,
            answer=answer,
            grounded=status == "answered" and bool(cited),
            sources=_sources(passages or [], cited or []),
            model=model,
            retrieval_top_score=None if top_score is None else round(top_score, 4),
            min_score=threshold,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        # Audit WITHOUT the question or answer text: they may contain patient details.
        event_bus.publish(
            db,
            DomainEvent(
                "assistant.asked",
                "assistant_query",
                str(query_id),
                str(actor.id),
                payload={
                    "status": status,
                    "grounded": response.grounded,
                    "sources": len(response.sources),
                    "top_score": response.retrieval_top_score,
                    "model": model,
                },
            ),
        )
        db.commit()
        return response

    # 1. Input guardrail: refused questions never reach retrieval or a model.
    guard = classify_question(question)
    if guard.category == "emergency":
        return finish("refused_emergency", EMERGENCY_MESSAGE)
    if guard.category == "clinical":
        return finish("refused_clinical", CLINICAL_MESSAGE)

    # 2. Retrieve, restricted to the embedding space of the current provider.
    try:
        query_vector = llm.embed([question])[0]
    except LLMProviderError as exc:
        raise ServiceUnavailableError("the assistant's embedding model is unavailable") from exc
    hits = search(db, query_vector, llm.embedding_model_id, get_settings().rag_top_k)
    top_score = hits[0].score if hits else None
    passages = [h for h in hits if h.score >= threshold]

    # 3. Nothing relevant -> say so instead of letting the model improvise.
    if not passages:
        return finish("no_answer", NO_ANSWER_MESSAGE, top_score=top_score)

    # 4. Generate a grounded answer.
    try:
        raw = llm.complete(build_messages(question, passages), temperature=0.0)
    except LLMProviderError as exc:
        raise ServiceUnavailableError("the assistant's language model is unavailable") from exc

    # 5. Verify: drop hallucinated citations, catch medical-sounding output.
    answer, cited = extract_citations(raw, len(passages))
    if answer_looks_clinical(answer):
        return finish(
            "refused_clinical", CLINICAL_MESSAGE, model=llm.chat_model_id, top_score=top_score
        )
    if NOT_FOUND.rstrip(".").lower() in answer.lower():
        return finish("no_answer", NO_ANSWER_MESSAGE, passages, [], llm.chat_model_id, top_score)
    return finish("answered", answer, passages, cited, llm.chat_model_id, top_score)
