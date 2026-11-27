"""Deterministic language understanding for the agents.

Rules handle the common phrasings instantly and predictably; an LLM is only asked
(with a JSON schema) when these return nothing. Ambiguous formats are refused rather
than guessed: "07/12" could be 7 December or 12 July, so it is not parsed.
"""

import re
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Literal

_WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tues": 1, "tue": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thurs": 3, "thur": 3, "thu": 3, "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}  # fmt: skip
_MONTHS = {
    name: number
    for number, names in enumerate(
        [("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
         ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
         ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
         ("dec", "december")],
        start=1,
    )
    for name in names
}  # fmt: skip


def _alternation(words) -> str:
    return "|".join(sorted(words, key=len, reverse=True))  # longest first: "tues" before "tue"


_WD = _alternation(_WEEKDAYS)
_MO = _alternation(_MONTHS)


# ------------------------------------------------------------------- dates
def parse_date(text: str, today: date) -> date | None:
    t = text.lower()
    if m := re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t):
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    if re.search(r"\bday after tomorrow\b", t):
        return today + timedelta(days=2)
    if re.search(r"\btomorrow\b", t):
        return today + timedelta(days=1)
    if re.search(r"\btoday\b", t):
        return today
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MO})\b", t) or re.search(
        rf"\b({_MO})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", t
    )
    if m:
        day_s, month_s = (m[1], m[2]) if m[1].isdigit() else (m[2], m[1])
        try:
            candidate = date(today.year, _MONTHS[month_s], int(day_s))
        except ValueError:
            return None
        return candidate if candidate >= today else candidate.replace(year=today.year + 1)
    if m := re.search(rf"\b(?:(this|next)\s+)?({_WD})\b", t):
        ahead = (_WEEKDAYS[m[2]] - today.weekday()) % 7
        if m[1] != "this" and ahead == 0:
            ahead = 7  # "Monday" said on a Monday means next week's
        return today + timedelta(days=ahead)
    return None


# ------------------------------------------------------------------- times
def parse_time(text: str) -> time | None:
    t = text.lower()
    if m := re.search(r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*(a\.?m\.?|p\.?m\.?)", t):
        hour = int(m[1]) % 12 + (12 if m[3].startswith("p") else 0)
        return time(hour, int(m[2] or 0))
    if m := re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", t):
        return time(int(m[1]), int(m[2]))
    if re.search(r"\b(noon|midday)\b", t):
        return time(12, 0)
    if m := re.search(r"\bat\s+(\d{1,2})\b(?!\s*(?:min|mins|minutes|-|/|\.\d))", t):
        hour = int(m[1])
        # Bare hour inside clinic hours: 9-12 are mornings, 1-5 afternoons.
        if 9 <= hour <= 12:
            return time(hour, 0)
        if 1 <= hour <= 5:
            return time(hour + 12, 0)
    return None


def parse_duration(text: str) -> int | None:
    t = text.lower()
    # Most specific phrases first: "half an hour" contains "an hour".
    if re.search(r"\bhalf an hour\b", t):
        return 30
    if re.search(r"\bquarter of an hour\b", t):
        return 15
    if re.search(r"\b(an?|one|1)\s*h(ou)?r\b|\b60\s*min", t):
        return 60
    if m := re.search(r"\b(\d{2,3})\s*(?:min|mins|minutes)\b", t):
        return int(m[1])
    return None


_VISIT_TYPES = [
    (r"\b(vaccin\w*|jab|flu shot|immuni[sz]ation)\b", "vaccination"),
    (r"\bfollow[\s-]?up\b", "follow_up"),
    (r"\blab review\b|\b(test )?results\b", "lab_review"),
    (r"\b(admin\w*|paperwork|forms?)\b", "administrative"),
]


def parse_visit_type(text: str) -> str:
    for pattern, visit_type in _VISIT_TYPES:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return visit_type
    return "consultation"


# ------------------------------------------------------------- references
_MRN = re.compile(r"\bMRN-[0-9A-Za-z]{8}\b")
_NAME_WORD = r"[A-Z][a-zA-Z'\-]+"
_NOT_NAMES = {w.title() for w in [*_WEEKDAYS, *_MONTHS]} | {
    "Dr", "Doctor", "Nurse", "Practitioner", "Today", "Tomorrow", "Next", "This", "UTC", "MRN",
}  # fmt: skip

# Lay terms and job titles -> provider specialty (as stored in the providers table)
_ALIASES_BY_SPECIALTY = {
    "Dermatology": ["dermatolog", "skin"],
    "Cardiology": ["cardiolog", "heart"],
    "Pediatrics": ["pediatric", "paediatric", "children", "child", "kids"],
    "Orthopedics": ["orthop", "bone", "joint"],
    "Endocrinology": ["endocrin", "hormone"],
    "Family Medicine": ["family medicine", "family doctor", "gp"],
    "Internal Medicine": ["internal medicine", "internist"],
    "Vaccination Clinic": ["vaccination clinic", "nurse practitioner"],
}
SPECIALTY_ALIASES = {alias: s for s, aliases in _ALIASES_BY_SPECIALTY.items() for alias in aliases}


def find_mrn(text: str) -> str | None:
    m = _MRN.search(text)
    return m[0].upper() if m else None


def _clean_name(words: list[str]) -> str | None:
    kept = [w for w in words if w.rstrip(".") not in _NOT_NAMES]
    return " ".join(kept) or None


def extract_patient_ref(text: str) -> str | None:
    """MRN if present, else a capitalised name after 'for/book/patient/schedule'."""
    if mrn := find_mrn(text):
        return mrn
    verbs = r"[Ff]or|[Bb]ook|[Pp]atient|[Ss]chedule|[Rr]eschedule"
    pattern = rf"\b(?:{verbs})\s+({_NAME_WORD}(?:\s+{_NAME_WORD}){{0,2}})"
    for m in re.finditer(pattern, text):
        words = m[1].split()
        if words[0].rstrip(".") in {"Dr", "Doctor", "Nurse"}:
            continue  # "Schedule Dr Rao for Maya" - that's the clinician
        if name := _clean_name(words):
            return name
    return None


@dataclass(frozen=True)
class ClinicianRef:
    name: str | None = None
    specialty: str | None = None

    def __bool__(self) -> bool:
        return bool(self.name or self.specialty)


def extract_clinician_ref(text: str) -> ClinicianRef:
    titles = r"[Dd]r\.?|[Dd]octor|[Nn]urse [Pp]ractitioner|NP"
    m = re.search(rf"\b(?:{titles})\s+({_NAME_WORD}(?:\s+{_NAME_WORD})?)", text)
    if m and (name := _clean_name(m[1].split())):
        return ClinicianRef(name=name)
    lowered = text.lower()
    for alias, specialty in sorted(SPECIALTY_ALIASES.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(alias)}", lowered):
            return ClinicianRef(specialty=specialty)
    if m := re.search(rf"\bwith\s+({_NAME_WORD}(?:\s+{_NAME_WORD})?)", text):
        if name := _clean_name(m[1].split()):
            return ClinicianRef(name=name)
    return ClinicianRef()


# ----------------------------------------------------------------- routing
Intent = Literal["book", "availability", "analytics", "knowledge", "unsupported"]

_BOOK = (
    r"\b(book|schedule|reserve|squeeze\b.*\bin|make (an|a) appointment|set up (an|a) appointment)\b"
)
_AVAILABILITY = r"\b(free|available|availability|open slots?|slots?|openings?|when can)\b"
_ANALYTICS = (
    r"\b(how many|number of|no-?show rate|cancellation rate|utili[sz]ation|busiest|quietest|"
    r"how busy|stats|statistics|metrics|kpis?)\b"
)
_POLICY = (
    r"\b(policy|fees?|allowed|before i|restrict\w*|what happens|how (do|can|should) i|do i need)\b"
)


def route_by_rules(text: str, today: date) -> Intent | None:
    """Return an intent only when the cues are unambiguous; None means 'not sure'."""
    lowered = text.lower()
    has_target = bool(
        extract_patient_ref(text)
        or extract_clinician_ref(text)
        or parse_date(text, today)
        or parse_time(text)
    )
    if re.search(_POLICY, lowered):
        return "knowledge"  # "How do I book…", "What happens after 3 no-shows…"
    if re.search(_BOOK, lowered) and has_target:
        return "book"
    if re.search(_AVAILABILITY, lowered) and (
        extract_clinician_ref(text) or parse_date(text, today)
    ):
        return "availability"
    if re.search(_ANALYTICS, lowered):
        return "analytics"
    if re.search(r"\?\s*$", text) or re.search(
        r"^(what|when|where|how|can|is|are|do|does|who|which)\b", lowered
    ):
        return "knowledge"  # a question without scheduling/analytics cues: try the documents
    return None
