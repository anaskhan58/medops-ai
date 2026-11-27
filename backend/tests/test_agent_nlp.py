"""Deterministic parsing used by the agents (fixed 'today' = Friday 2026-11-27)."""

from datetime import date, time

import pytest

from app.modules.agents.nlp import (
    extract_clinician_ref,
    extract_patient_ref,
    parse_date,
    parse_duration,
    parse_time,
    parse_visit_type,
    route_by_rules,
)

TODAY = date(2026, 11, 27)  # a Friday


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("tomorrow", date(2026, 11, 28)),
        ("day after tomorrow", date(2026, 11, 29)),
        ("today please", TODAY),
        ("on Monday", date(2026, 11, 30)),
        ("this friday", TODAY),
        ("friday", date(2026, 12, 4)),  # said on a Friday -> next week's
        ("next Friday", date(2026, 12, 4)),
        ("thurs", date(2026, 12, 3)),
        ("7 Dec", date(2026, 12, 7)),
        ("December 7th", date(2026, 12, 7)),
        ("5 Jan", date(2027, 1, 5)),  # already past this year -> next year
        ("on 2026-12-07", date(2026, 12, 7)),
        ("07/12", None),  # ambiguous day/month: refused, not guessed
        ("31 Feb", None),
        ("no date here", None),
    ],
)
def test_parse_date(text, expected):
    assert parse_date(text, TODAY) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("at 2pm", time(14, 0)),
        ("9:30 am", time(9, 30)),
        ("12pm", time(12, 0)),
        ("at 14:30", time(14, 30)),
        ("around noon", time(12, 0)),
        ("at 3", time(15, 0)),  # bare hour in clinic hours -> afternoon
        ("at 10", time(10, 0)),
        ("at 8", None),  # outside clinic hours: don't guess
        ("for 30 minutes", None),
        ("on 2026-12-07", None),
    ],
)
def test_parse_time(text, expected):
    assert parse_time(text) == expected


def test_duration_and_visit_type():
    assert parse_duration("an hour") == 60
    assert parse_duration("for 45 minutes") == 45
    assert parse_duration("half an hour") == 30
    assert parse_duration("tomorrow") is None
    assert parse_visit_type("flu shot please") == "vaccination"
    assert parse_visit_type("a follow-up visit") == "follow_up"
    assert parse_visit_type("to go over test results") == "lab_review"
    assert parse_visit_type("regular visit") == "consultation"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Book Maya Okafor with Dr Rao tomorrow at 2pm", "Maya Okafor"),
        ("Schedule Dr Rao for Liam Okafor on Monday", "Liam Okafor"),
        ("book MRN-ab12cd34 with Dr. Anika Rao", "MRN-AB12CD34"),
        ("Book an appointment for Monday", None),
        ("could u squeeze maya okafor in", None),  # lowercase names: left to the LLM
    ],
)
def test_patient_reference(text, expected):
    assert extract_patient_ref(text) == expected


@pytest.mark.parametrize(
    ("text", "name", "specialty"),
    [
        ("with Dr. Anika Rao on Monday", "Anika Rao", None),
        ("with Dr Rao Tuesday", "Rao", None),
        ("Nurse Practitioner Jo Park", "Jo Park", None),
        ("with the skin doctor", None, "Dermatology"),
        ("the cardiologist", None, "Cardiology"),
        ("nothing relevant", None, None),
    ],
)
def test_clinician_reference(text, name, specialty):
    ref = extract_clinician_ref(text)
    assert (ref.name, ref.specialty) == (name, specialty)


@pytest.mark.parametrize(
    ("message", "intent"),
    [
        ("Book Maya Okafor with Dr Rao tomorrow at 2pm", "book"),
        ("Is Dr Rao free tomorrow?", "availability"),
        ("What's the no-show rate this month?", "analytics"),
        ("How many patients are registered?", "analytics"),
        ("Is parking free?", "knowledge"),  # 'free' without a clinician/date is not availability
        ("How do I book an appointment?", "knowledge"),  # how-to question, not a booking
        ("What happens after three no-shows?", "knowledge"),  # policy, not a metric
        ("tell me a joke", None),  # rules unsure -> LLM or default
    ],
)
def test_rule_router(message, intent):
    assert route_by_rules(message, TODAY) == intent
