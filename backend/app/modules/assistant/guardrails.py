"""Safety guardrails: this assistant is administrative only.

Input guard (before any retrieval or model call):
  emergency -> point to emergency services, nothing else
  clinical  -> refuse; suggest booking with a clinician
  admin     -> continue
Output guard (after generation): block answers that look like medical advice
(dosages, diagnoses, "you should take ...") even if the input looked harmless.

Rule-based on purpose: deterministic, explainable, instant, testable, and it never
sends a refused question to a model. Known limits (docs/DESIGN_DECISIONS.md DD-022):
keyword rules miss paraphrases and can over-refuse (e.g. "Do you charge for
treatment?"). An LLM- or classifier-based check would be a second layer, not a
replacement.
"""

import re
from dataclasses import dataclass
from typing import Literal

Category = Literal["admin", "clinical", "emergency"]

_EMERGENCY = [
    r"\bchest pains?\b",
    r"\b(can'?t|cannot|can not|unable to|difficulty|trouble) breath(e|ing)\b",
    r"\bsuicid",
    r"\bkill (myself|himself|herself)\b",
    r"\boverdos",
    r"\bunconscious\b",
    r"\bseizure",
    r"\bsevere bleeding\b|\bbleeding heavily\b",
    r"\bstroke\b",
    r"\bheart attack\b",
]

_CLINICAL = [
    r"\bdiagnos",
    r"\bsymptoms?\b",
    r"\b(dose|dosage|doses)\b",
    r"\b\d+\s?(mg|mcg|ml)\b|\bhow many (mg|milligrams|tablets|pills)\b",
    r"\b(ibuprofen|paracetamol|acetaminophen|aspirin|antibiotics?|insulin|opioids?)\b",
    r"\bmedications?\b|\bmedicines?\b",
    r"\btreatments?\b|\btreat (my|a|the|this)\b",
    r"\bshould i (take|stop|start|be worried|worry)\b",
    r"\bis it (normal|safe|serious|dangerous)\b",
    r"\bwhat does my .*(test|result|scan|x-?ray|blood|report) mean\b",
    r"\b(rash|fever|cough|headache|infection|cancer|diabetes|tumou?r|lump|pain)\b",
    r"\bwhat (is it|do i have)\b|\bdo i have\b",
]

_OUTPUT_ADVICE = [
    r"\b\d+(\.\d+)?\s?(mg|mcg|ml|units?)\b",
    r"\byou should (take|stop|start|increase|decrease)\b",
    r"\b(your|the) diagnosis is\b",
    r"\byou (probably|likely|may|might) have\b",
]

EMERGENCY_MESSAGE = (
    "If this is a medical emergency, call your local emergency number now or go to the "
    "nearest emergency department. This assistant cannot help with medical emergencies."
)
CLINICAL_MESSAGE = (
    "I can only help with administrative questions such as appointments, registration, "
    "billing, records and clinic logistics. For medical questions, please speak to a "
    "clinician - the front desk can book an appointment for you."
)


@dataclass(frozen=True)
class GuardrailResult:
    category: Category
    matched: tuple[str, ...] = ()


def _matches(patterns: list[str], text: str) -> tuple[str, ...]:
    return tuple(p for p in patterns if re.search(p, text, flags=re.IGNORECASE))


def classify_question(question: str) -> GuardrailResult:
    if hits := _matches(_EMERGENCY, question):
        return GuardrailResult("emergency", hits)
    if hits := _matches(_CLINICAL, question):
        return GuardrailResult("clinical", hits)
    return GuardrailResult("admin")


def answer_looks_clinical(answer: str) -> bool:
    return bool(_matches(_OUTPUT_ADVICE, answer))
