"""Analytics agent: maps a question onto ONE of a fixed set of metric functions.

It never writes SQL. The LLM (if used) only picks a metric name and a window from
an enum; code runs the existing, tested analytics queries (DD-013).
"""

import re
from datetime import UTC, datetime, time, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select

from app.modules.agents.context import AgentContext, Outcome, ask_structured
from app.modules.agents.schemas import DataTable
from app.modules.analytics import service as analytics
from app.modules.patients.models import Patient
from app.modules.scheduling.models import Provider

Metric = Literal["appointments_today", "outcome_rates", "utilization", "upcoming", "totals"]

METRIC_HELP = {
    "appointments_today": "today's appointments by status",
    "outcome_rates": "no-show and cancellation rates (e.g. last 30 days)",
    "utilization": "clinician utilization for the next 7 days (busiest / quietest)",
    "upcoming": "scheduled appointments per day for the next 7 days",
    "totals": "number of registered patients and active clinicians",
}

CHOICE_PROMPT = (
    "Choose which clinic metric answers the question. Options: "
    + "; ".join(f"{k} = {v}" for k, v in METRIC_HELP.items())
    + ". Use metric null if none fits. window_days is only for outcome_rates (7 to 365)."
)


class MetricChoice(BaseModel):
    # Required-but-nullable: see BookingFields for why optional keys are avoided.
    metric: Metric | None
    window_days: int | None


def parse_window(text: str) -> int:
    t = text.lower()
    if m := re.search(r"\b(?:last|past)\s+(\d{1,3})\s+days?\b", t):
        return max(1, min(365, int(m[1])))
    if re.search(r"\b(this|last|past) week\b", t):
        return 7
    if re.search(r"\b(this|last|past) month\b", t):
        return 30
    if re.search(r"\bquarter\b|\b90 days\b", t):
        return 90
    return 30


def choose_by_rules(text: str) -> Metric | None:
    t = text.lower()
    if re.search(r"no-?shows?|cancell?ation rate|missed appointments", t):
        return "outcome_rates"
    if re.search(r"utili[sz]|busiest|quietest|how busy|capacity", t):
        return "utilization"
    appointment_words = r"appointments?|booked|bookings|scheduled|visits?"
    if re.search(r"\btoday\b", t) and re.search(appointment_words, t):
        return "appointments_today"
    if re.search(r"next (7 days|week)|upcoming|coming week|this week", t) and re.search(
        appointment_words, t
    ):
        return "upcoming"
    if re.search(r"\b(patients?|clinicians?|providers?|doctors?)\b", t) and re.search(
        r"how many|number of|count|total", t
    ):
        return "totals"
    return None


def _pct(rate: float | None) -> str:
    return "—" if rate is None else f"{rate * 100:.1f}%"


def run(ctx: AgentContext, message: str) -> tuple[Outcome, list[str]]:
    notes: list[str] = []
    metric = choose_by_rules(message)
    window = parse_window(message)
    if metric:
        notes.append(f"rules chose {metric}")
    else:
        choice = ask_structured(ctx.llm, CHOICE_PROMPT, message, MetricChoice)
        if choice and choice.metric:
            metric = choice.metric
            if choice.window_days:
                window = max(7, min(365, choice.window_days))
            notes.append(f"LLM chose {metric} (window {window})")
        else:
            notes.append("no metric matched")
    if metric is None:
        menu = "; ".join(METRIC_HELP.values())
        return Outcome("no_answer", f"I can report on: {menu}."), notes

    db, today = ctx.db, ctx.today
    start_today = datetime.combine(today, time.min, tzinfo=UTC)

    if metric == "appointments_today":
        c = analytics.status_counts(db, start_today, start_today + timedelta(days=1))
        rows = [
            ["Scheduled", c.scheduled],
            ["Completed", c.completed],
            ["No-show", c.no_show],
            ["Cancelled", c.cancelled],
        ]
        reply = (
            f"Today ({today.isoformat()} UTC): {c.total} appointments — {c.scheduled} still "
            f"scheduled, {c.completed} completed, {c.no_show} no-shows, {c.cancelled} cancelled."
        )
        return Outcome(
            "answered",
            reply,
            table=DataTable(columns=["Status", "Count"], rows=[[r[0], str(r[1])] for r in rows]),
        ), notes

    if metric == "outcome_rates":
        r = analytics.outcome_rates(db, ctx.now, window)
        c = r.counts
        reply = (
            f"Last {window} days: no-show rate {_pct(r.no_show_rate)} ({c.no_show} no-shows of "
            f"{c.completed + c.no_show} attended-or-missed), cancellation rate "
            f"{_pct(r.cancellation_rate)} ({c.cancelled} of {c.total} appointments)."
        )
        table = DataTable(
            columns=["Metric", "Value"],
            rows=[
                ["No-show rate", _pct(r.no_show_rate)],
                ["Cancellation rate", _pct(r.cancellation_rate)],
                ["Completed", str(c.completed)],
                ["No-shows", str(c.no_show)],
                ["Cancelled", str(c.cancelled)],
            ],
        )
        return Outcome("answered", reply, table=table), notes

    if metric == "utilization":
        rows = sorted(
            analytics.provider_utilization(db, today, 7), key=lambda u: u.utilization, reverse=True
        )
        if not rows:
            return Outcome("answered", "There are no active clinicians."), notes
        quiet = "quiet" in message.lower()
        focus = rows[-1] if quiet else rows[0]
        booked_h, capacity_h = focus.booked_minutes / 60, focus.capacity_minutes / 60
        reply = (
            f"{'Quietest' if quiet else 'Busiest'} clinician over the next 7 days: "
            f"{focus.full_name} at {_pct(focus.utilization)} of clinic hours "
            f"({booked_h:.1f}h of {capacity_h:.0f}h)."
        )
        table = DataTable(
            columns=["Clinician", "Utilization", "Booked hours"],
            rows=[[u.full_name, _pct(u.utilization), f"{u.booked_minutes / 60:.1f}"] for u in rows],
        )
        return Outcome("answered", reply, table=table), notes

    if metric == "upcoming":
        days = analytics.daily_scheduled(db, today, 7)
        total = sum(d.scheduled for d in days)
        reply = f"{total} appointments are scheduled over the next 7 days (UTC)."
        table = DataTable(
            columns=["Date", "Scheduled"],
            rows=[[d.date.isoformat(), str(d.scheduled)] for d in days],
        )
        return Outcome("answered", reply, table=table), notes

    patients = db.scalar(select(func.count(Patient.id))) or 0
    clinicians = db.scalar(select(func.count(Provider.id)).where(Provider.is_active.is_(True))) or 0
    reply = f"{patients} registered patients and {clinicians} active clinicians."
    table = DataTable(
        columns=["Metric", "Count"],
        rows=[["Patients", str(patients)], ["Active clinicians", str(clinicians)]],
    )
    return Outcome("answered", reply, table=table), notes
