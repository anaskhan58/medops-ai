"""Scheduling agent: answers availability questions and PROPOSES bookings.

It never books. A proposal is stored and a human confirms it (see service.confirm_proposal).
Every value that reaches the database is resolved and checked by code: the LLM (when
used) only extracts raw phrases such as "next Tuesday" or "the skin doctor".
"""

import difflib
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from pydantic import BaseModel
from sqlalchemy import select

from app.core.events import DomainEvent, event_bus
from app.llm.base import LLMProvider
from app.modules.agents.context import AgentContext, Outcome, ask_structured
from app.modules.agents.models import AgentProposal
from app.modules.agents.nlp import (
    ClinicianRef,
    extract_clinician_ref,
    extract_patient_ref,
    find_mrn,
    parse_date,
    parse_duration,
    parse_time,
    parse_visit_type,
)
from app.modules.agents.schemas import Option
from app.modules.identity.models import Role
from app.modules.patients import service as patients
from app.modules.patients.models import Patient
from app.modules.scheduling import service as scheduling
from app.modules.scheduling.models import Provider
from app.modules.scheduling.schemas import AppointmentCreate

PROPOSAL_TTL = timedelta(minutes=15)
_WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

EXTRACTION_PROMPT = (
    "Extract appointment details from the staff member's message. Copy each value exactly "
    "as written (names, phrases like 'next Tuesday' or '2pm'). Use null for anything not "
    "mentioned. Never invent values."
)


class BookingFields(BaseModel):
    # Required-but-nullable on purpose: with optional keys the JSON-schema grammar lets the
    # model silently omit them (observed: 'clinician' never returned, 'patient' dropped
    # after an unrelated call). Required keys force an explicit value-or-null decision.
    patient: str | None
    clinician: str | None
    date_phrase: str | None
    time_phrase: str | None


def fmt_day(d: date) -> str:
    return f"{_WEEKDAY_NAMES[d.weekday()]} {d.day} {_MONTH_NAMES[d.month - 1]}"


def fmt_time(t: datetime | time) -> str:
    return f"{t.hour:02d}:{t.minute:02d}"


def next_weekday(d: date) -> date:
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def booking_message(
    patient: Patient, provider: Provider, day: date, at: str, minutes: int, visit_type: str
) -> str:
    """Canonical, unambiguous request the rules parse exactly - used for one-click options."""
    return (
        f"Book {patient.mrn} with {provider.full_name} on {day.isoformat()} at {at} "
        f"for {minutes} minutes ({visit_type.replace('_', ' ')})"
    )


# ------------------------------------------------------------- resolution
def resolve_clinicians(ctx: AgentContext, ref: ClinicianRef) -> list[Provider]:
    providers = scheduling.list_providers(ctx.db)
    if ref.specialty:
        return [p for p in providers if p.specialty == ref.specialty]
    if not ref.name:
        return []
    ignore = {"dr", "doctor", "nurse", "practitioner", "np", "the"}
    tokens = [t for t in re.findall(r"[a-z]+", ref.name.lower()) if t not in ignore]
    if not tokens:
        return []
    exact = [p for p in providers if set(tokens) <= set(re.findall(r"[a-z]+", p.full_name.lower()))]
    if exact:
        return exact
    # Typo tolerance on surnames. One wrong letter in a 3-letter name scores 0.667, so the
    # cutoff is 0.6. Safe because the human sees the resolved full name before confirming,
    # and several close matches produce a clarification question instead of a guess.
    surnames = {p.full_name.split()[-1].lower(): p for p in providers}
    close = difflib.get_close_matches(tokens[-1], list(surnames), n=3, cutoff=0.6)
    return [surnames[c] for c in close]


def resolve_patients(ctx: AgentContext, ref: str) -> list[Patient]:
    if mrn := find_mrn(ref):
        patient = ctx.db.scalar(select(Patient).where(Patient.mrn == mrn))
        return [patient] if patient else []
    tokens = re.findall(r"[a-z'\-]+", ref.lower())
    if not tokens:
        return []
    candidates, _ = patients.list_patients(ctx.db, tokens[-1], limit=50, offset=0)
    return [
        p
        for p in candidates
        if all(t in f"{p.first_name} {p.last_name}".lower().split() for t in tokens)
    ]


# ------------------------------------------------------------- extraction
@dataclass
class BookingRequest:
    patient_ref: str | None
    clinician_ref: ClinicianRef
    day: date | None
    at: time | None


def extract_request(
    llm: LLMProvider, message: str, today: date, mode: str, notes: list[str]
) -> BookingRequest:
    """Rules first; one schema-constrained LLM call only for fields the rules missed.

    The LLM returns raw phrases; dates and times are still parsed by code, so a model
    can never invent "2026-13-45" or book outside what the parser understands.
    """
    req = BookingRequest(
        extract_patient_ref(message),
        extract_clinician_ref(message),
        parse_date(message, today),
        parse_time(message),
    )
    wanted = [req.clinician_ref, req.day] + ([req.patient_ref, req.at] if mode == "book" else [])
    if all(wanted) or not llm.supports_structured_output:
        return req
    fields = ask_structured(llm, EXTRACTION_PROMPT, message, BookingFields)
    if fields is None:
        notes.append("LLM extraction unavailable or invalid")
        return req
    filled = []
    if not req.patient_ref and fields.patient:
        req.patient_ref = fields.patient
        filled.append("patient")
    if not req.clinician_ref and fields.clinician:
        ref = extract_clinician_ref(fields.clinician)
        req.clinician_ref = ref or ClinicianRef(name=fields.clinician)
        filled.append("clinician")
    if not req.day and fields.date_phrase and (day := parse_date(fields.date_phrase, today)):
        req.day = day
        filled.append("date")
    if not req.at and fields.time_phrase and (at := parse_time(fields.time_phrase)):
        req.at = at
        filled.append("time")
    notes.append(f"LLM extraction filled: {', '.join(filled) or 'nothing'}")
    return req


# ------------------------------------------------------------------ agent
def run(ctx: AgentContext, message: str, mode: str) -> tuple[Outcome, list[str]]:
    """mode: 'book' or 'availability'. Returns (outcome, notes for the trace)."""
    notes: list[str] = []
    req = extract_request(ctx.llm, message, ctx.today, mode, notes)
    patient_ref, clinician_ref, day, at = req.patient_ref, req.clinician_ref, req.day, req.at
    minutes = parse_duration(message) or 30
    visit_type = parse_visit_type(message)
    notes.append(
        f"patient={patient_ref!r} clinician={clinician_ref.name or clinician_ref.specialty!r} "
        f"date={day} time={at} minutes={minutes} type={visit_type}"
    )

    if not 10 <= minutes <= 120:
        return Outcome("needs_clarification", "Appointments can be 10 to 120 minutes long."), notes

    # 1. Clinician
    providers = scheduling.list_providers(ctx.db)
    if not clinician_ref:
        options = [
            Option(label=p.full_name, message=f"{message} with {p.full_name}") for p in providers
        ]
        return Outcome("needs_clarification", "Which clinician?", options), notes
    matches = resolve_clinicians(ctx, clinician_ref)
    if not matches:
        wanted_text = clinician_ref.name or clinician_ref.specialty
        options = [
            Option(label=p.full_name, message=f"{message} with {p.full_name}") for p in providers
        ]
        return Outcome(
            "needs_clarification", f"I couldn't find a clinician matching '{wanted_text}'.", options
        ), notes
    if len(matches) > 1:
        options = [
            Option(label=f"{p.full_name} ({p.specialty})", message=f"{message} with {p.full_name}")
            for p in matches
        ]
        return Outcome(
            "needs_clarification", "Several clinicians match. Which one?", options
        ), notes
    provider = matches[0]

    # 2. Day
    if day is None:
        if mode == "availability":
            day = next_weekday(ctx.today)
        else:
            first = next_weekday(ctx.today)
            days = [first]
            while len(days) < 3:
                days.append(next_weekday(days[-1] + timedelta(days=1)))
            options = [
                Option(label=fmt_day(d), message=f"{message} on {d.isoformat()}") for d in days
            ]
            return Outcome("needs_clarification", "Which day?", options), notes
    if day.weekday() >= 5:
        monday = next_weekday(day)
        return Outcome(
            "needs_clarification",
            f"The clinic is closed on {fmt_day(day)} (weekend).",
            [Option(label=f"Try {fmt_day(monday)}", message=f"{message} on {monday.isoformat()}")],
        ), notes

    slots = scheduling.availability(ctx.db, provider.id, day, minutes)
    slot_times = [fmt_time(s.start_at) for s in slots]

    # 3. Resolve the patient if one was named (needed for booking; optional for availability)
    patient: Patient | None = None
    if patient_ref:
        found = resolve_patients(ctx, patient_ref)
        if not found:
            return Outcome(
                "needs_clarification",
                f"No patient matches '{patient_ref}'. Check the name or use the MRN.",
            ), notes
        if len(found) > 1:
            options = [
                Option(
                    label=f"{p.first_name} {p.last_name} · {p.mrn} · born {p.date_of_birth}",
                    message=f"{message} (patient {p.mrn})",
                )
                for p in found[:6]
            ]
            return Outcome(
                "needs_clarification",
                f"{len(found)} patients match '{patient_ref}'. Which one?",
                options,
            ), notes
        patient = found[0]

    can_book = ctx.user.role in (Role.ADMIN, Role.STAFF)

    def book_options(times: list[str]) -> list[Option]:
        if not (patient and can_book):
            return []
        return [
            Option(
                label=f"Book {t}",
                message=booking_message(patient, provider, day, t, minutes, visit_type),
            )
            for t in times
        ]

    # 4. Availability answer (or booking request without a time)
    if mode == "availability" or at is None:
        if not slots:
            nxt = next_weekday(day + timedelta(days=1))
            return Outcome(
                "answered" if mode == "availability" else "needs_clarification",
                f"{provider.full_name} has no free {minutes}-minute slots on {fmt_day(day)}.",
                [
                    Option(
                        label=f"Check {fmt_day(nxt)}",
                        message=f"Is {provider.full_name} free on {nxt.isoformat()}?",
                    )
                ],
            ), notes
        shown = ", ".join(slot_times[:12]) + ("…" if len(slot_times) > 12 else "")
        if mode == "availability":
            reply = (
                f"{provider.full_name} has {len(slots)} free {minutes}-minute slots "
                f"on {fmt_day(day)} (UTC): {shown}."
            )
            return Outcome("answered", reply, book_options(slot_times[:6])), notes
        if not can_book:
            return Outcome(
                "refused", "Your role can check availability but cannot book appointments."
            ), notes
        if patient is None:
            return Outcome(
                "needs_clarification", "Which patient? Include their name or MRN."
            ), notes
        return Outcome(
            "needs_clarification",
            f"Which time on {fmt_day(day)} with {provider.full_name}? Free slots (UTC): {shown}.",
            book_options(slot_times[:8]),
        ), notes

    # 5. Booking request with a time
    if not can_book:
        return Outcome(
            "refused", "Your role can check availability but cannot book appointments."
        ), notes
    if patient is None:
        return Outcome("needs_clarification", "Which patient? Include their name or MRN."), notes
    start = datetime.combine(day, at, tzinfo=UTC)
    end = start + timedelta(minutes=minutes)
    if problem := scheduling.slot_problem(ctx.db, provider.id, patient.id, start, end):
        nearest = sorted(slots, key=lambda s: abs((s.start_at - start).total_seconds()))[:4]
        nearest_times = sorted(fmt_time(s.start_at) for s in nearest)
        return Outcome(
            "needs_clarification",
            f"I can't book {fmt_time(at)} on {fmt_day(day)}: {problem}."
            + (f" Nearest free times: {', '.join(nearest_times)}." if nearest_times else ""),
            book_options(nearest_times),
        ), notes

    payload = AppointmentCreate(
        patient_id=patient.id,
        provider_id=provider.id,
        start_at=start,
        duration_minutes=minutes,
        visit_type=visit_type,
    ).model_dump(mode="json")
    summary = (
        f"Book {patient.first_name} {patient.last_name} ({patient.mrn}) with {provider.full_name} "
        f"on {fmt_day(day)} {fmt_time(start)}–{fmt_time(end)} UTC ({visit_type.replace('_', ' ')})"
    )
    proposal = AgentProposal(
        kind="book_appointment",
        payload=payload,
        summary=summary,
        created_by_id=ctx.user.id,
        expires_at=ctx.now + PROPOSAL_TTL,
    )
    ctx.db.add(proposal)
    ctx.db.flush()
    event_bus.publish(
        ctx.db,
        DomainEvent(
            "agent.proposal.created",
            "agent_proposal",
            str(proposal.id),
            str(ctx.user.id),
            payload={
                "kind": proposal.kind,
                "provider_id": str(provider.id),
                "patient_id": str(patient.id),
            },
        ),
    )
    notes.append(f"proposal {proposal.id} created (pending human confirmation)")
    return Outcome(
        "needs_confirmation", f"Ready to book: {summary}. Please confirm.", proposal=proposal
    ), notes
