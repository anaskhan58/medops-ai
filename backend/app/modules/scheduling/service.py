"""Scheduling rules: booking with conflict detection, status FSM, availability."""

import uuid
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import Select, and_, func, or_, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError
from app.core.events import DomainEvent, event_bus
from app.core.types import utcnow
from app.modules.identity.models import User
from app.modules.patients.models import Patient
from app.modules.scheduling.models import (
    ALLOWED_TRANSITIONS,
    Appointment,
    AppointmentStatus,
    Provider,
)
from app.modules.scheduling.schemas import AppointmentCreate, ProviderCreate, Slot

_WITH_RELATIONS = (selectinload(Appointment.patient), selectinload(Appointment.provider))


# ---------------------------------------------------------------- providers
def list_providers(db: Session, active_only: bool = True) -> list[Provider]:
    stmt = select(Provider).order_by(Provider.full_name)
    if active_only:
        stmt = stmt.where(Provider.is_active.is_(True))
    return list(db.scalars(stmt))


def get_provider(db: Session, provider_id: uuid.UUID) -> Provider:
    provider = db.get(Provider, provider_id)
    if provider is None:
        raise NotFoundError("provider not found")
    return provider


def create_provider(db: Session, data: ProviderCreate, actor: User) -> Provider:
    provider = Provider(**data.model_dump())
    db.add(provider)
    db.flush()
    event_bus.publish(
        db, DomainEvent("provider.created", "provider", str(provider.id), str(actor.id))
    )
    db.commit()
    return provider


# ------------------------------------------------------------- appointments
def _clinic_window(day: date) -> tuple[datetime, datetime]:
    s = get_settings()
    open_at = datetime.combine(day, time(hour=s.clinic_open_hour), tzinfo=UTC)
    close_at = open_at + timedelta(hours=s.clinic_close_hour - s.clinic_open_hour)
    return open_at, close_at


def _validate_slot(start: datetime, end: datetime) -> None:
    if start <= utcnow():
        raise BusinessRuleError("appointments must be booked in the future")
    if start.weekday() >= 5:
        raise BusinessRuleError("clinic is closed on weekends")
    open_at, close_at = _clinic_window(start.date())
    if start < open_at or end > close_at:
        raise BusinessRuleError(
            f"appointment must fall within clinic hours {open_at:%H:%M}-{close_at:%H:%M} UTC"
        )


_OVERLAP_CONSTRAINT_PREFIX = "ex_appointments_"


def _violated_constraint(exc: IntegrityError) -> str:
    """Name of the violated constraint, from the driver's diagnostics (psycopg)."""
    diag = getattr(exc.orig, "diag", None)
    return getattr(diag, "constraint_name", None) or ""


def _overlapping(start: datetime, end: datetime) -> Select:
    """Two intervals [a,b) and [c,d) overlap iff a < d and c < b."""
    return select(Appointment).where(
        Appointment.status == AppointmentStatus.SCHEDULED,
        Appointment.start_at < end,
        Appointment.end_at > start,
    )


def slot_problem(
    db: Session,
    provider_id: uuid.UUID,
    patient_id: uuid.UUID | None,
    start: datetime,
    end: datetime,
) -> str | None:
    """Dry run of the booking rules: why this slot can't be booked, or None if it can.

    Used by the scheduling agent to answer before proposing. It is advisory only - the
    real booking re-checks everything under locks and constraints.
    """
    try:
        _validate_slot(start, end)
    except BusinessRuleError as exc:
        return exc.message
    who = [Appointment.provider_id == provider_id]
    if patient_id is not None:
        who.append(Appointment.patient_id == patient_id)
    clash = db.scalar(_overlapping(start, end).where(or_(*who)).limit(1))
    if clash is None:
        return None
    if clash.provider_id == provider_id:
        return "the clinician already has an appointment at that time"
    return "the patient already has an appointment at that time"


def book_appointment(
    db: Session, data: AppointmentCreate, actor: User, *, commit: bool = True
) -> Appointment:
    """Book with full validation. `commit=False` lets a caller (the agent proposal
    confirmation) make the booking and its own bookkeeping one atomic transaction."""
    start = data.start_at.astimezone(UTC)
    end = start + timedelta(minutes=data.duration_minutes)
    _validate_slot(start, end)

    # Two layers of protection against double-booking:
    # 1. Lock the provider row (SELECT ... FOR UPDATE on PostgreSQL) so concurrent
    #    bookings for the same provider are serialised, then check for overlaps
    #    -> friendly 409 message in the common case.
    # 2. PostgreSQL exclusion constraints (migration b7e2c91d4a10) reject any
    #    overlap the check missed, e.g. the same patient booked with two different
    #    providers at the same instant (different provider rows = different locks).
    provider = db.scalar(select(Provider).where(Provider.id == data.provider_id).with_for_update())
    if provider is None or not provider.is_active:
        raise NotFoundError("provider not found or inactive")
    if db.get(Patient, data.patient_id) is None:
        raise NotFoundError("patient not found")

    clash = db.scalar(
        _overlapping(start, end)
        .where(
            or_(
                Appointment.provider_id == data.provider_id,
                Appointment.patient_id == data.patient_id,
            )
        )
        .limit(1)
    )
    if clash is not None:
        who = "provider" if clash.provider_id == data.provider_id else "patient"
        raise ConflictError(f"{who} already has an appointment in this time range")

    appt = Appointment(
        patient_id=data.patient_id,
        provider_id=data.provider_id,
        start_at=start,
        end_at=end,
        visit_type=data.visit_type,
        notes=data.notes,
        created_by_id=actor.id,
    )
    db.add(appt)
    try:
        db.flush()
    except IntegrityError as exc:
        constraint = _violated_constraint(exc)
        if not constraint.startswith(_OVERLAP_CONSTRAINT_PREFIX):
            raise
        db.rollback()
        who = "patient" if "patient" in constraint else "provider"
        raise ConflictError(f"{who} already has an appointment in this time range") from exc
    event_bus.publish(
        db,
        DomainEvent(
            "appointment.booked",
            "appointment",
            str(appt.id),
            str(actor.id),
            payload={
                "provider_id": str(appt.provider_id),
                "patient_id": str(appt.patient_id),
                "start_at": start.isoformat(),
            },
        ),
    )
    if commit:
        db.commit()
    return get_appointment(db, appt.id)


def get_appointment(db: Session, appointment_id: uuid.UUID) -> Appointment:
    appt = db.scalar(
        select(Appointment).where(Appointment.id == appointment_id).options(*_WITH_RELATIONS)
    )
    if appt is None:
        raise NotFoundError("appointment not found")
    return appt


def change_status(
    db: Session, appointment_id: uuid.UUID, new_status: AppointmentStatus, actor: User
) -> Appointment:
    appt = get_appointment(db, appointment_id)
    if new_status not in ALLOWED_TRANSITIONS[appt.status]:
        raise BusinessRuleError(f"cannot change status from {appt.status} to {new_status}")
    old = appt.status
    appt.status = new_status
    db.flush()
    event_bus.publish(
        db,
        DomainEvent(
            f"appointment.{new_status.value}",
            "appointment",
            str(appt.id),
            str(actor.id),
            payload={"from": old.value, "to": new_status.value},
        ),
    )
    db.commit()
    return get_appointment(db, appt.id)


def list_appointments(
    db: Session,
    *,
    provider_id: uuid.UUID | None = None,
    patient_id: uuid.UUID | None = None,
    status: AppointmentStatus | None = None,
    start_from: datetime | None = None,
    start_to: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Appointment], int]:
    conditions = []
    if provider_id:
        conditions.append(Appointment.provider_id == provider_id)
    if patient_id:
        conditions.append(Appointment.patient_id == patient_id)
    if status:
        conditions.append(Appointment.status == status)
    if start_from:
        conditions.append(Appointment.start_at >= start_from)
    if start_to:
        conditions.append(Appointment.start_at < start_to)
    where = and_(true(), *conditions)
    total = db.scalar(select(func.count(Appointment.id)).where(where)) or 0
    rows = db.scalars(
        select(Appointment)
        .where(where)
        .options(*_WITH_RELATIONS)
        .order_by(Appointment.start_at, Appointment.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows), total


def availability(db: Session, provider_id: uuid.UUID, day: date, slot_minutes: int) -> list[Slot]:
    """Free fixed-size slots for one provider on one day.

    Sweep line: slots are generated in time order and compared with the
    provider's booked intervals (also time-ordered, non-overlapping), so one
    pointer walks the bookings once. O(S + A) after the DB returns A sorted
    bookings; S = number of candidate slots.
    """
    get_provider(db, provider_id)
    if day.weekday() >= 5:
        return []
    open_at, close_at = _clinic_window(day)
    booked = list(
        db.scalars(
            _overlapping(open_at, close_at)
            .where(Appointment.provider_id == provider_id)
            .order_by(Appointment.start_at)
        )
    )
    now = utcnow()
    step = timedelta(minutes=slot_minutes)
    slots: list[Slot] = []
    i = 0
    cursor = open_at
    while cursor + step <= close_at:
        slot_end = cursor + step
        while i < len(booked) and booked[i].end_at <= cursor:
            i += 1  # this booking is entirely before the slot; never needed again
        busy = i < len(booked) and booked[i].start_at < slot_end
        if not busy and cursor > now:
            slots.append(Slot(start_at=cursor, end_at=slot_end))
        cursor = slot_end
    return slots
