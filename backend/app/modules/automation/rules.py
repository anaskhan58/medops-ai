"""Automation rules: event -> idempotent business effect (creating or closing tasks).

Delivery is AT-LEAST-ONCE (a worker can crash after doing work but before recording
it, and failed events are retried). Effects are made EFFECTIVELY-ONCE by deriving a
business idempotency key from the business fact, not from the delivery: e.g. one
"no_show_follow_up:<appointment id>" task no matter how many times, or via how many
duplicate events, the no-show is delivered. The UNIQUE constraint on
tasks.idempotency_key is the backstop if two workers race.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.types import utcnow
from app.modules.automation.models import OutboxEvent, Task, TaskPriority, TaskStatus
from app.modules.documents.models import Document, DocumentStatus, DocumentType
from app.modules.scheduling.models import Appointment, AppointmentStatus


@dataclass(frozen=True)
class Rule:
    name: str
    events: frozenset[str]
    handle: Callable[[Session, OutboxEvent], None]


def create_task_once(db: Session, key: str, event: OutboxEvent, **fields) -> Task | None:
    """Insert a task unless one with this idempotency key already exists."""
    if db.scalar(select(Task.id).where(Task.idempotency_key == key)) is not None:
        return None  # duplicate delivery or duplicate event: effect already applied
    task = Task(idempotency_key=key, source_event_id=str(event.id), **fields)
    db.add(task)
    db.flush()  # a concurrent duplicate fails HERE on the UNIQUE constraint -> retried later
    return task


def _next_business_noon(now: datetime) -> datetime:
    day = now.date() + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return datetime.combine(day, time(12, 0), tzinfo=UTC)


def _appointment(db: Session, event: OutboxEvent) -> Appointment | None:
    return db.get(Appointment, uuid.UUID(event.entity_id))


def no_show_follow_up(db: Session, event: OutboxEvent) -> None:
    appt = _appointment(db, event)
    if appt is None or appt.status != AppointmentStatus.NO_SHOW:
        return  # state changed since the event: nothing to do
    create_task_once(
        db,
        f"no_show_follow_up:{appt.id}",
        event,
        kind="no_show_follow_up",
        title="Call patient after a missed appointment",
        details=f"Missed appointment on {appt.start_at:%Y-%m-%d %H:%M} UTC. Offer to rebook.",
        patient_id=appt.patient_id,
        appointment_id=appt.id,
        due_at=_next_business_noon(utcnow()),
    )


def short_notice_booking(db: Session, event: OutboxEvent) -> None:
    appt = _appointment(db, event)
    if appt is None or appt.status != AppointmentStatus.SCHEDULED:
        return
    if appt.start_at - event.occurred_at > timedelta(hours=24):
        return
    create_task_once(
        db,
        f"short_notice_confirm:{appt.id}",
        event,
        kind="short_notice_confirm",
        title="Phone the patient to confirm a short-notice appointment",
        details=f"Booked less than 24 h ahead for {appt.start_at:%Y-%m-%d %H:%M} UTC.",
        priority=TaskPriority.HIGH,
        patient_id=appt.patient_id,
        appointment_id=appt.id,
        due_at=appt.start_at - timedelta(hours=2),
    )


def document_review(db: Session, event: OutboxEvent) -> None:
    doc = db.get(Document, uuid.UUID(event.entity_id))
    if doc is None or doc.status != DocumentStatus.NEEDS_REVIEW:
        return
    create_task_once(
        db,
        f"review_document:{doc.id}",
        event,
        kind="review_document",
        title=f"Review {doc.doc_type.value.replace('_', ' ')} document: {doc.filename}",
        details=f"Extraction confidence indicator: {doc.confidence}.",
        priority=TaskPriority.HIGH if doc.confidence == "low" else TaskPriority.NORMAL,
        patient_id=doc.patient_id,
        document_id=doc.id,
        due_at=_next_business_noon(utcnow()),
    )


def close_review_task(db: Session, event: OutboxEvent) -> None:
    task = db.scalar(
        select(Task).where(Task.idempotency_key == f"review_document:{event.entity_id}")
    )
    if task and task.status in (TaskStatus.OPEN, TaskStatus.IN_PROGRESS):
        task.status = TaskStatus.DONE  # naturally idempotent: done stays done
        task.completed_at = utcnow()


def referral_follow_up(db: Session, event: OutboxEvent) -> None:
    doc = db.get(Document, uuid.UUID(event.entity_id))
    if (
        doc is None
        or doc.status != DocumentStatus.APPROVED
        or doc.doc_type != DocumentType.REFERRAL
    ):
        return
    specialty = (doc.fields.get("requested_specialty") or {}).get(
        "value"
    ) or "the requested specialty"
    urgent = (doc.fields.get("urgency") or {}).get("value") == "urgent"
    create_task_once(
        db,
        f"referral_booking:{doc.id}",
        event,
        kind="referral_booking",
        title=f"Book a {specialty} appointment for an approved referral",
        details="Referral approved by staff. Contact the patient to schedule.",
        priority=TaskPriority.HIGH if urgent else TaskPriority.NORMAL,
        patient_id=doc.patient_id,
        document_id=doc.id,
        due_at=_next_business_noon(utcnow()),
    )


RULES: list[Rule] = [
    Rule("no_show_follow_up", frozenset({"appointment.no_show"}), no_show_follow_up),
    Rule("short_notice_booking", frozenset({"appointment.booked"}), short_notice_booking),
    Rule("document_review", frozenset({"document.processed"}), document_review),
    Rule(
        "close_review_task",
        frozenset({"document.approved", "document.rejected"}),
        close_review_task,
    ),
    Rule("referral_follow_up", frozenset({"document.approved"}), referral_follow_up),
]


def automation_event_names() -> set[str]:
    return {name for rule in RULES for name in rule.events}


def handle_event(db: Session, event: OutboxEvent) -> list[str]:
    """Run every rule subscribed to this event. Returns the rule names that ran."""
    ran = []
    for rule in RULES:
        if event.name in rule.events:
            rule.handle(db, event)
            ran.append(rule.name)
    return ran
