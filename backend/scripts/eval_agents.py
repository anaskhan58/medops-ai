"""Evaluate the agent router and booking-field extraction: rules only vs rules + LLM.

Usage (from backend/):
    uv run python scripts/eval_agents.py                 # rules only (no model)
    uv run python scripts/eval_agents.py --provider ollama

Uses evals/agent_eval.json. No database needed. Prints observed numbers only.
"""

import argparse
import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("--provider", choices=["mock", "ollama"], default="mock")
args = parser.parse_args()
os.environ["MEDOPS_LLM_PROVIDER"] = args.provider
os.environ.setdefault("MEDOPS_DATABASE_URL", "sqlite://")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.types import utcnow  # noqa: E402
from app.llm import get_llm_provider  # noqa: E402
from app.modules.agents.context import CountingLLM, ask_structured  # noqa: E402
from app.modules.agents.graph import ROUTE_PROMPT, RouteChoice  # noqa: E402
from app.modules.agents.nlp import _WEEKDAYS, route_by_rules  # noqa: E402
from app.modules.agents.scheduling_agent import extract_request  # noqa: E402

EVAL = json.loads(
    (Path(__file__).resolve().parents[1] / "evals" / "agent_eval.json").read_text("utf-8")
)


def expected_date(spec: str, today: date) -> date:
    if spec == "today":
        return today
    if spec == "tomorrow":
        return today + timedelta(days=1)
    if spec.startswith("iso:"):
        return date.fromisoformat(spec[4:])
    ahead = (_WEEKDAYS[spec.split(":")[1]] - today.weekday()) % 7 or 7
    return today + timedelta(days=ahead)


def main() -> None:
    today = utcnow().date()
    llm = CountingLLM(get_llm_provider())
    print(f"provider={llm.name} structured_output={llm.supports_structured_output} today={today}\n")

    # ---- routing
    rules_ok = combined_ok = 0
    routing_llm_calls, routing_seconds = 0, 0.0
    for case in EVAL["routing"]:
        by_rules = route_by_rules(case["message"], today)
        final = by_rules
        if by_rules is None:
            before, t0 = llm.calls, time.perf_counter()
            choice = ask_structured(llm, ROUTE_PROMPT, case["message"], RouteChoice)
            routing_seconds += time.perf_counter() - t0
            routing_llm_calls += llm.calls - before
            final = choice.intent if choice else "knowledge"
        rules_ok += by_rules == case["intent"]
        combined_ok += final == case["intent"]
        if final != case["intent"]:
            expected = case["intent"]
            print(
                f"  route miss: {case['message']!r} expected {expected}, got {final} ({by_rules=})"
            )
    n = len(EVAL["routing"])
    print(f"Routing ({n} messages): rules alone {rules_ok}/{n}; with fallback {combined_ok}/{n}; "
          f"LLM calls {routing_llm_calls}, {routing_seconds:.1f}s total\n")  # fmt: skip

    # ---- extraction
    field_names = ["patient", "clinician", "date", "time"]
    totals = {f: [0, 0] for f in field_names}  # field -> [rules correct, combined correct]
    ext_calls, ext_seconds = 0, 0.0
    for case in EVAL["extraction"]:
        rules_notes: list[str] = []
        rules = extract_request(_NoLLM(), case["message"], today, "book", rules_notes)
        before, t0 = llm.calls, time.perf_counter()
        combined_notes: list[str] = []
        combined = extract_request(llm, case["message"], today, "book", combined_notes)
        ext_seconds += time.perf_counter() - t0
        ext_calls += llm.calls - before
        for label, req, slot in (("rules", rules, 0), ("combined", combined, 1)):
            got = {
                "patient": (req.patient_ref or "").lower() == case["patient"].lower(),
                "clinician": case["clinician"]
                in (req.clinician_ref.name or req.clinician_ref.specialty or "").lower(),
                "date": req.day == expected_date(case["date"], today),
                "time": req.at is not None and req.at.strftime("%H:%M") == case["time"],
            }
            for f in field_names:
                totals[f][slot] += got[f]
            if label == "combined" and not all(got.values()):
                wrong = [f for f, ok in got.items() if not ok]
                print(f"  extraction miss {wrong}: {case['message']!r} notes={combined_notes}")
    m = len(EVAL["extraction"])
    print(f"Booking-field extraction ({m} messages, fields correct):")
    for f in field_names:
        print(f"  {f:9s} rules {totals[f][0]}/{m}   with fallback {totals[f][1]}/{m}")
    print(f"  LLM calls {ext_calls}, {ext_seconds:.1f}s total")


class _NoLLM:
    """Stand-in that forces the rules-only path."""

    supports_structured_output = False


if __name__ == "__main__":
    main()
