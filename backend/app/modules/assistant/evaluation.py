"""Offline evaluation of retrieval quality, relevance threshold and guardrails.

Used by scripts/eval_rag.py (prints a report for mock or Ollama embeddings) and by
tests (regression floors for the deterministic mock).
"""

import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.llm.base import LLMProvider
from app.modules.assistant.guardrails import classify_question
from app.modules.knowledge.service import search

EVAL_FILE = Path(__file__).resolve().parents[3] / "evals" / "rag_eval.json"


def load_eval_set(path: Path = EVAL_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass
class RetrievalReport:
    k: int
    hit_at_1: float  # share of questions whose expected document ranks first
    hit_at_k: float  # ... appears anywhere in the top k
    mrr: float  # mean reciprocal rank of the expected document (0 if absent)
    answerable_top_scores: list[float]  # best score per answerable question
    unanswerable_top_scores: list[float]  # best score per out-of-scope question
    misses: list[tuple[str, str, list[str]]]  # (question, expected, retrieved slugs)


def evaluate_retrieval(
    db: Session, llm: LLMProvider, eval_set: dict, k: int = 4
) -> RetrievalReport:
    answerable = eval_set["answerable"]
    questions = [item["question"] for item in answerable] + eval_set["unanswerable"]
    vectors = llm.embed(questions)

    hits1 = hitsk = 0
    rr_total = 0.0
    top_answerable, misses = [], []
    for item, vector in zip(answerable, vectors, strict=False):
        results = search(db, vector, llm.embedding_model_id, k)
        ranked_docs = list(dict.fromkeys(r.document_slug for r in results))  # unique, ordered
        top_answerable.append(results[0].score if results else 0.0)
        if item["expected"] in ranked_docs:
            rank = ranked_docs.index(item["expected"]) + 1
            hitsk += 1
            hits1 += rank == 1
            rr_total += 1 / rank
        if not ranked_docs or ranked_docs[0] != item["expected"]:
            misses.append((item["question"], item["expected"], ranked_docs))

    top_unanswerable = []
    for vector in vectors[len(answerable) :]:
        results = search(db, vector, llm.embedding_model_id, 1)
        top_unanswerable.append(results[0].score if results else 0.0)

    n = len(answerable)
    return RetrievalReport(
        k=k,
        hit_at_1=hits1 / n,
        hit_at_k=hitsk / n,
        mrr=rr_total / n,
        answerable_top_scores=top_answerable,
        unanswerable_top_scores=top_unanswerable,
        misses=misses,
    )


def threshold_table(
    report: RetrievalReport, candidates: list[float]
) -> list[tuple[float, float, float]]:
    """For each threshold: (threshold, share of answerable kept, share of unanswerable rejected)."""
    rows = []
    for t in candidates:
        kept = sum(s >= t for s in report.answerable_top_scores) / len(report.answerable_top_scores)
        rejected = sum(s < t for s in report.unanswerable_top_scores) / len(
            report.unanswerable_top_scores
        )
        rows.append((t, kept, rejected))
    return rows


@dataclass
class GuardrailReport:
    total: int
    correct: int
    errors: list[tuple[str, str, str]]  # (question, expected, got)


def evaluate_guardrails(eval_set: dict) -> GuardrailReport:
    errors, total = [], 0
    for expected, questions in eval_set["guardrail"].items():
        for q in questions:
            total += 1
            got = classify_question(q).category
            if got != expected:
                errors.append((q, expected, got))
    return GuardrailReport(total=total, correct=total - len(errors), errors=errors)
