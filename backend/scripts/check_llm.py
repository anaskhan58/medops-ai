"""Smoke-test the configured model server: one chat, one structured call, one embedding.

Usage (from backend/), e.g. against Ollama's OpenAI-compatible endpoint:
    $env:MEDOPS_LLM_PROVIDER = "openai"; $env:MEDOPS_LLM_BASE_URL = "http://127.0.0.1:11434/v1"
    uv run python scripts/check_llm.py

Prints what happened and how long it took. Sends only a fixed synthetic sentence.
"""

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("MEDOPS_DATABASE_URL", "sqlite://")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import BaseModel  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.llm import ChatMessage, get_llm_provider  # noqa: E402


class Choice(BaseModel):
    doc_type: str


def main() -> None:
    s = get_settings()
    llm = get_llm_provider(s)
    print(f"provider={s.llm_provider} base_url={s.llm_base_url} chat={llm.chat_model_id}")
    checks = {
        "chat": lambda: llm.complete([ChatMessage("user", "Reply with the single word: ready")]),
        "structured": lambda: Choice.model_validate(
            llm.complete_json(
                [
                    ChatMessage("system", "Classify the document: referral or insurance."),
                    ChatMessage(
                        "user", "Insurer: Northwind Health Mutual (synthetic). Member ID: X-1"
                    ),
                ],
                Choice.model_json_schema(),
            )
        ),
        "embedding": lambda: f"{len(llm.embed(['synthetic test sentence'])[0])} dimensions",
    }
    failed = False
    for name, run in checks.items():
        t0 = time.perf_counter()
        try:
            result = run()
            print(f"  {name:<10} ok    {time.perf_counter() - t0:6.2f}s  {str(result)[:60]!r}")
        except Exception as exc:  # report every check, then exit non-zero
            failed = True
            print(
                f"  {name:<10} FAIL  {time.perf_counter() - t0:6.2f}s  {type(exc).__name__}: {exc}"
            )
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
