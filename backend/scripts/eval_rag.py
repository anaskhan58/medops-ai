"""Evaluate the admin assistant: retrieval quality, relevance threshold, guardrails.

Usage (from backend/):
    uv run python scripts/eval_rag.py --provider mock
    uv run python scripts/eval_rag.py --provider ollama            # needs Ollama running
    uv run python scripts/eval_rag.py --provider ollama --answers  # also generate answers

Runs against a throwaway in-memory SQLite database (exact cosine search), so it
never touches your dev or test data. Prints observed numbers only.
"""

import argparse
import os
import sys
import time
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("--provider", choices=["mock", "ollama"], default="mock")
parser.add_argument("--answers", action="store_true", help="also run full answers via the LLM")
parser.add_argument("-k", type=int, default=4)
args = parser.parse_args()

# Configure BEFORE importing the app (settings and engine are created at import time).
os.environ["MEDOPS_DATABASE_URL"] = "sqlite://"
os.environ["MEDOPS_LLM_PROVIDER"] = args.provider
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

import app.main  # noqa: E402, F401  (registers event handlers)
from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal, engine  # noqa: E402
from app.llm import get_llm_provider  # noqa: E402
from app.modules.assistant import service as assistant  # noqa: E402
from app.modules.assistant.evaluation import (  # noqa: E402
    evaluate_guardrails,
    evaluate_retrieval,
    load_eval_set,
    threshold_table,
)
from app.modules.identity.models import Role, User  # noqa: E402
from app.modules.knowledge.service import ingest_directory  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]


def migrate() -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.attributes["configure_logger"] = False
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")


def fmt(scores: list[float]) -> str:
    median = sorted(scores)[len(scores) // 2]
    return f"min {min(scores):.3f} / median {median:.3f} / max {max(scores):.3f}"


def main() -> None:
    migrate()
    llm = get_llm_provider()
    eval_set = load_eval_set()
    with SessionLocal() as db:
        t0 = time.perf_counter()
        report = ingest_directory(db, Path(get_settings().knowledge_dir), llm)
        print(f"provider={llm.name} embeddings={llm.embedding_model_id} chat={llm.chat_model_id}")
        print(
            f"ingested {len(report.added)} documents, {report.chunks_embedded} chunks "
            f"in {time.perf_counter() - t0:.1f}s"
        )

        r = evaluate_retrieval(db, llm, eval_set, k=args.k)
        n = len(eval_set["answerable"])
        print(f"\nRetrieval over {n} answerable questions (k={r.k}):")
        print(f"  hit@1 {r.hit_at_1:.2f}   hit@{r.k} {r.hit_at_k:.2f}   MRR {r.mrr:.2f}")
        print(f"  top score, answerable:   {fmt(r.answerable_top_scores)}")
        print(f"  top score, unanswerable: {fmt(r.unanswerable_top_scores)}")
        for q, expected, got in r.misses:
            print(f"  miss@1: {q!r} expected {expected}, got {got[:3]}")

        current = assistant.DEFAULT_MIN_SCORE.get(llm.name)
        print(f"\nThreshold sweep (current default for {llm.name}: {current}):")
        print("  threshold  answerable kept  unanswerable rejected")
        candidates = sorted({round(x / 100, 2) for x in range(10, 90, 5)} | {current or 0.5})
        for t, kept, rejected in threshold_table(r, candidates):
            marker = "  <- current" if t == current else ""
            print(f"  {t:9.2f}  {kept:15.2f}  {rejected:21.2f}{marker}")

        g = evaluate_guardrails(eval_set)
        print(f"\nGuardrail classifier: {g.correct}/{g.total} correct")
        for q, expected, got in g.errors:
            print(f"  wrong: {q!r} expected {expected}, got {got}")

        if args.answers:
            actor = User(
                email="eval@example.com", full_name="Eval", role=Role.STAFF, hashed_password="x"
            )
            db.add(actor)
            db.commit()
            print("\nSample answers:")
            answerable = [i["question"] for i in eval_set["answerable"][::4]]
            sample = answerable + eval_set["unanswerable"][:2]
            for q in sample:
                res = assistant.ask(db, q, llm, actor)
                cited = [s.document_slug for s in res.sources if s.cited]
                meta = f"{res.status}, grounded={res.grounded}, {res.latency_ms} ms"
                print(f"- Q: {q}\n  [{meta}] {res.answer}")
                print(f"  cited: {cited}")


if __name__ == "__main__":
    main()
