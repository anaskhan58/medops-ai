from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.modules.patients.models import Patient
from app.modules.scheduling.models import Appointment, AppointmentStatus, Provider, VisitType

S = AppointmentStatus


@pytest.fixture
def world(db):
    p1 = Provider(full_name="Dr. Alpha", specialty="FM", department="PC")
    p2 = Provider(full_name="Dr. Beta", specialty="Derm", department="SC")
    patients = [
        Patient(
            mrn=f"MRN-AN{i:04d}",
            first_name=f"A{i}",
            last_name="Stats",
            date_of_birth=date(1980, 1, 1),
        )
        for i in range(6)
    ]
    db.add_all([p1, p2, *patients])
    db.commit()
    return db, p1, p2, patients


def _add(db, provider, patient, start: datetime, status: AppointmentStatus, minutes: int = 30):
    db.add(
        Appointment(
            provider_id=provider.id,
            patient_id=patient.id,
            start_at=start,
            end_at=start + timedelta(minutes=minutes),
            status=status,
            visit_type=VisitType.CONSULTATION,
        )
    )


def _at(days: int, hour: int) -> datetime:
    return datetime.combine(datetime.now(UTC).date() + timedelta(days=days), time(hour), tzinfo=UTC)


def test_summary_counts_rates_and_utilization(client, staff_headers, world):
    db, p1, p2, pts = world
    # Past 30 days: 3 completed, 1 no-show, 1 cancelled
    _add(db, p1, pts[0], _at(-2, 10), S.COMPLETED)
    _add(db, p1, pts[1], _at(-3, 10), S.COMPLETED)
    _add(db, p2, pts[2], _at(-4, 10), S.COMPLETED)
    _add(db, p2, pts[3], _at(-5, 10), S.NO_SHOW)
    _add(db, p1, pts[4], _at(-6, 10), S.CANCELLED)
    # Outside the 30-day window: must be ignored
    _add(db, p1, pts[5], _at(-45, 10), S.NO_SHOW)
    # Upcoming: two scheduled with Dr. Alpha in 3 days (60 min total), one cancelled
    _add(db, p1, pts[0], _at(3, 10), S.SCHEDULED)
    _add(db, p1, pts[1], _at(3, 11), S.SCHEDULED)
    _add(db, p2, pts[2], _at(3, 12), S.CANCELLED)
    db.commit()

    resp = client.get("/api/v1/dashboard/summary", headers=staff_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["total_patients"] == 6
    assert body["active_providers"] == 2

    last30 = body["last_30d"]
    assert last30["counts"] == {"scheduled": 0, "completed": 3, "cancelled": 1, "no_show": 1}
    assert last30["no_show_rate"] == 0.25  # 1 / (3 completed + 1 no-show)
    assert last30["cancellation_rate"] == 0.2  # 1 / 5 appointments

    upcoming = {d["date"]: d["scheduled"] for d in body["upcoming_7d"]}
    assert len(upcoming) == 7
    assert upcoming[(datetime.now(UTC).date() + timedelta(days=3)).isoformat()] == 2
    assert sum(upcoming.values()) == 2  # cancelled one not counted

    util = {u["full_name"]: u for u in body["provider_utilization_7d"]}
    # Any 7 consecutive days contain exactly 5 weekdays: 5 x 8 h x 60 = 2400 min capacity
    assert util["Dr. Alpha"]["capacity_minutes"] == 2400
    assert util["Dr. Alpha"]["booked_minutes"] == 60
    assert util["Dr. Alpha"]["utilization"] == 0.025
    assert util["Dr. Beta"]["booked_minutes"] == 0


def test_today_counts(client, staff_headers, world):
    db, p1, _p2, pts = world
    _add(db, p1, pts[0], _at(0, 0), S.NO_SHOW)
    _add(db, p1, pts[1], _at(0, 23), S.SCHEDULED)
    _add(db, p1, pts[2], _at(1, 0), S.SCHEDULED)  # tomorrow 00:00 -> not today (half-open)
    db.commit()
    today = client.get("/api/v1/dashboard/summary", headers=staff_headers).json()["today"]
    assert today == {"scheduled": 1, "completed": 0, "cancelled": 0, "no_show": 1}


def test_empty_database_rates_are_null_not_division_errors(client, staff_headers):
    body = client.get("/api/v1/dashboard/summary", headers=staff_headers).json()
    assert body["last_30d"]["no_show_rate"] is None
    assert body["last_30d"]["cancellation_rate"] is None
    assert body["provider_utilization_7d"] == []


def test_summary_requires_auth_but_any_role(client, provider_headers):
    assert client.get("/api/v1/dashboard/summary").status_code == 401
    assert client.get("/api/v1/dashboard/summary", headers=provider_headers).status_code == 200
