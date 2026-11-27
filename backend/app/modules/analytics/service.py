"""Read-only operational metrics.

Each public function is a fixed, parameterised query ("query template"). The
dashboard calls them directly; the Milestone 5 analytics agent will be allowed to
call *only* these functions instead of generating free-form SQL.

All windows are UTC and half-open: [start, end).
"""

from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.types import utcnow
from app.modules.analytics.schemas import (
    DailyCount,
    DashboardSummary,
    OutcomeRates,
    ProviderUtilization,
    StatusCounts,
)
from app.modules.patients.models import Patient
from app.modules.scheduling.models import Appointment, AppointmentStatus, Provider


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


def status_counts(db: Session, start: datetime, end: datetime) -> StatusCounts:
    rows = db.execute(
        select(Appointment.status, func.count(Appointment.id))
        .where(Appointment.start_at >= start, Appointment.start_at < end)
        .group_by(Appointment.status)
    ).all()
    return StatusCounts(**{status.value: count for status, count in rows})


def daily_scheduled(db: Session, first_day: date, days: int) -> list[DailyCount]:
    start, end = _midnight(first_day), _midnight(first_day + timedelta(days=days))
    starts = db.scalars(
        select(Appointment.start_at).where(
            Appointment.status == AppointmentStatus.SCHEDULED,
            Appointment.start_at >= start,
            Appointment.start_at < end,
        )
    )
    per_day = Counter(s.date() for s in starts)  # bucketing in Python: portable across DBs
    return [
        DailyCount(
            date=first_day + timedelta(days=i), scheduled=per_day[first_day + timedelta(days=i)]
        )
        for i in range(days)
    ]


def outcome_rates(db: Session, now: datetime, window_days: int) -> OutcomeRates:
    counts = status_counts(db, now - timedelta(days=window_days), now)
    attended_or_missed = counts.completed + counts.no_show
    return OutcomeRates(
        window_days=window_days,
        counts=counts,
        # Exact ratios: rounding is a presentation concern, done once in the UI.
        # Rounding here too would double-round (0.10945 -> 0.1095 -> "11.0%" instead of "10.9%").
        no_show_rate=counts.no_show / attended_or_missed if attended_or_missed else None,
        cancellation_rate=counts.cancelled / counts.total if counts.total else None,
    )


def provider_utilization(db: Session, first_day: date, days: int) -> list[ProviderUtilization]:
    """Booked minutes / clinic-hour capacity per active provider over [first_day, +days)."""
    s = get_settings()
    weekdays = sum(1 for i in range(days) if (first_day + timedelta(days=i)).weekday() < 5)
    capacity = weekdays * (s.clinic_close_hour - s.clinic_open_hour) * 60

    start, end = _midnight(first_day), _midnight(first_day + timedelta(days=days))
    booked: dict = defaultdict(int)
    rows = db.execute(
        select(Appointment.provider_id, Appointment.start_at, Appointment.end_at).where(
            Appointment.status.in_([AppointmentStatus.SCHEDULED, AppointmentStatus.COMPLETED]),
            Appointment.start_at >= start,
            Appointment.start_at < end,
        )
    )
    for provider_id, a_start, a_end in rows:
        booked[provider_id] += int((a_end - a_start).total_seconds() // 60)

    providers = db.scalars(
        select(Provider).where(Provider.is_active.is_(True)).order_by(Provider.full_name)
    )
    return [
        ProviderUtilization(
            provider_id=p.id,
            full_name=p.full_name,
            booked_minutes=booked[p.id],
            capacity_minutes=capacity,
            utilization=booked[p.id] / capacity if capacity else 0.0,
        )
        for p in providers
    ]


def dashboard_summary(db: Session) -> DashboardSummary:
    now = utcnow()
    today = now.date()
    return DashboardSummary(
        generated_at=now,
        total_patients=db.scalar(select(func.count(Patient.id))) or 0,
        active_providers=db.scalar(
            select(func.count(Provider.id)).where(Provider.is_active.is_(True))
        )
        or 0,
        today=status_counts(db, _midnight(today), _midnight(today + timedelta(days=1))),
        upcoming_7d=daily_scheduled(db, today, 7),
        last_30d=outcome_rates(db, now, 30),
        provider_utilization_7d=provider_utilization(db, today, 7),
    )
