"""Index knowledge_base/*.md into the configured database with the configured LLM provider.

Usage (from backend/, after `alembic upgrade head`):
    uv run python scripts/ingest_knowledge.py
    $env:MEDOPS_LLM_PROVIDER = "ollama"; uv run python scripts/ingest_knowledge.py

Idempotent: unchanged documents are skipped. Switching provider re-embeds everything,
because vectors from different embedding models must never be compared.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.main  # noqa: E402, F401  (registers the audit event handler)
from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.llm import get_llm_provider  # noqa: E402
from app.modules.knowledge.service import ingest_directory  # noqa: E402


def main() -> None:
    llm = get_llm_provider()
    with SessionLocal() as db:
        report = ingest_directory(db, Path(get_settings().knowledge_dir), llm)
    print(
        f"{report.embedding_model}: added {len(report.added)}, updated {len(report.updated)}, "
        f"unchanged {len(report.unchanged)}, removed {len(report.removed)}, "
        f"chunks embedded {report.chunks_embedded}"
    )


if __name__ == "__main__":
    main()
