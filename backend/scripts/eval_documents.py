"""Evaluate document classification + field extraction: rules only vs rules + LLM.

Usage (from backend/):
    uv run python scripts/eval_documents.py                    # rules only
    uv run python scripts/eval_documents.py --provider ollama  # rules only AND rules + LLM

Uses evals/document_eval.json (synthetic). No database needed. Prints observed numbers only.

Scoring per expected field:
  correct        extracted, marked valid, equals the expected normalised value
                 (or: expected null and nothing valid was extracted)
  missing        expected a value, nothing valid extracted -> the reviewer fills it in (safe)
  wrong_valid    a VALID-looking value that is wrong -> the dangerous error a reviewer
                 might approve without noticing. This is the number to drive to zero.
"""

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

os.environ.setdefault("MEDOPS_DATABASE_URL", "sqlite://")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.llm.base import LLMProvider  # noqa: E402
from app.llm.mock import MockLLMProvider  # noqa: E402
from app.modules.agents.context import CountingLLM  # noqa: E402
from app.modules.documents.extraction import extract  # noqa: E402

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "evals" / "document_eval.json").read_text("utf-8")
)["cases"]
FREE_TEXT = {"patient_name", "referring_clinician", "insurer"}
TODAY = date(2026, 11, 27)  # fixed so "expired" / "date of birth in range" are reproducible


def same(name: str, got: str, want: str) -> bool:
    if name in FREE_TEXT:

        def canon(s: str) -> str:
            return re.sub(r"^(dr|mr|mrs|ms)\.?\s+", "", s.strip().lower()).strip(" .")

        return canon(got) == canon(want)
    if name == "new_email":
        return got.lower() == want.lower()
    return got == want


@dataclass
class Score:
    type_ok: int = 0
    correct: int = 0
    missing: int = 0
    wrong_valid: int = 0
    slots: int = 0
    llm_calls: int = 0
    seconds: float = 0.0
    errors: list[str] = field(default_factory=list)


def evaluate(llm: LLMProvider, cases: list[dict] = CASES) -> dict[str, Score]:
    """Return a Score per case kind plus 'all'."""
    scores: dict[str, Score] = {"all": Score()}
    for case in cases:
        counting = CountingLLM(llm)
        t0 = time.perf_counter()
        result = extract(case["text"], counting, TODAY)
        elapsed = time.perf_counter() - t0
        for key in ("all", case["kind"]):
            s = scores.setdefault(key, Score())
            s.llm_calls += counting.calls
            s.seconds += elapsed
            s.type_ok += result.doc_type.value == case["doc_type"]
            if result.doc_type.value != case["doc_type"]:
                s.errors.append(f"{case['id']}: type {result.doc_type.value}")
            for name, want in case["fields"].items():
                s.slots += 1
                got = result.fields.get(name)
                valid = got is not None and got.valid and got.value is not None
                if want is None:
                    if valid:
                        s.wrong_valid += 1
                        s.errors.append(f"{case['id']}.{name}: expected none, got {got.value!r}")
                    else:
                        s.correct += 1
                elif not valid:
                    s.missing += 1
                    s.errors.append(f"{case['id']}.{name}: missing")
                elif same(name, got.value, want):
                    s.correct += 1
                else:
                    s.wrong_valid += 1
                    s.errors.append(f"{case['id']}.{name}: {got.value!r} != {want!r}")
    return scores


def report(label: str, scores: dict[str, Score], n_cases: dict[str, int]) -> None:
    print(f"== {label}")
    for kind, s in scores.items():
        print(
            f"  {kind:<10} cases={n_cases[kind]:>2}  doc_type={s.type_ok}/{n_cases[kind]}  "
            f"fields correct={s.correct}/{s.slots} missing={s.missing} "
            f"wrong_valid={s.wrong_valid}  llm_calls={s.llm_calls}  seconds={s.seconds:.1f}"
        )
    for err in scores["all"].errors:
        print(f"    - {err}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provider", choices=["mock", "ollama", "openai"], default="mock")
    args = parser.parse_args()
    n_cases: dict[str, int] = {"all": len(CASES)}
    for c in CASES:
        n_cases[c["kind"]] = n_cases.get(c["kind"], 0) + 1

    print(f"cases={len(CASES)} today={TODAY}\n")
    report("rules only (no model)", evaluate(MockLLMProvider()), n_cases)
    if args.provider != "mock":
        from app.core.config import get_settings
        from app.llm import get_llm_provider

        settings = get_settings().model_copy(update={"llm_provider": args.provider})
        llm = get_llm_provider(settings)
        report(f"rules + LLM ({llm.chat_model_id})", evaluate(llm), n_cases)


if __name__ == "__main__":
    main()
