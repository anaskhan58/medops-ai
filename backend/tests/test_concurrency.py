"""Race-condition tests. PostgreSQL only: SQLite has no row locks or exclusion constraints.

Each test starts N threads, each with its own DB session/connection, lines them up on a
barrier and fires the bookings at the same moment. Whatever the interleaving, exactly
one booking may succeed.
"""

import threading
import uuid
from collections import Counter
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.core.errors import ConflictError
from app.modules.identity.models import Role, User
from app.modules.patients.models import Patient
from app.modules.scheduling import service
from app.modules.scheduling.models import Appointment, Provider, VisitType
from app.modules.scheduling.schemas import AppointmentCreate
from tests.conftest import future_weekday_at, make_user, requires_postgres

pytestmark = requires_postgres
N = 5


def _patients(db, n: int) -> list[uuid.UUID]:
    rows = [
        Patient(
            mrn=f"MRN-RACE{i:04d}",
            first_name=f"P{i}",
            last_name="Race",
            date_of_birth=date(1990, 1, 1),
        )
        for i in range(n)
    ]
    db.add_all(rows)
    db.commit()
    return [p.id for p in rows]


def _providers(db, n: int) -> list[uuid.UUID]:
    rows = [Provider(full_name=f"Dr. Race {i}", specialty="FM", department="PC") for i in range(n)]
    db.add_all(rows)
    db.commit()
    return [p.id for p in rows]


def _race(actor_id: uuid.UUID, payloads: list[AppointmentCreate]) -> Counter:
    barrier = threading.Barrier(len(payloads))
    outcomes: list[str] = []
    lock = threading.Lock()

    def worker(payload: AppointmentCreate) -> None:
        with SessionLocal() as session:
            actor = session.get(User, actor_id)
            barrier.wait()
            try:
                service.book_appointment(session, payload, actor)
                result = "booked"
            except ConflictError:
                result = "conflict"
            except Exception as exc:  # anything else is a bug - surface it
                result = f"error:{type(exc).__name__}:{exc}"
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=worker, args=(p,)) for p in payloads]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return Counter(outcomes)


def test_same_provider_same_slot_exactly_one_wins(db):
    actor = make_user(db, "racer@test.example", Role.STAFF)
    (provider_id,) = _providers(db, 1)
    patient_ids = _patients(db, N)
    start = future_weekday_at(10)
    payloads = [
        AppointmentCreate(patient_id=pid, provider_id=provider_id, start_at=start)
        for pid in patient_ids
    ]
    assert _race(actor.id, payloads) == Counter({"booked": 1, "conflict": N - 1})


def test_same_patient_different_providers_exactly_one_wins(db):
    """The provider row lock can't help here (five different rows are locked);
    the patient exclusion constraint is what guarantees correctness."""
    actor = make_user(db, "racer@test.example", Role.STAFF)
    provider_ids = _providers(db, N)
    (patient_id,) = _patients(db, 1)
    start = future_weekday_at(11)
    payloads = [
        AppointmentCreate(patient_id=patient_id, provider_id=prov, start_at=start)
        for prov in provider_ids
    ]
    assert _race(actor.id, payloads) == Counter({"booked": 1, "conflict": N - 1})


def test_constraint_blocks_overlap_even_when_service_is_bypassed(db):
    (provider_id,) = _providers(db, 1)
    p1, p2 = _patients(db, 2)
    start = future_weekday_at(14)

    def appt(patient_id, offset_min: int) -> Appointment:
        s = start + timedelta(minutes=offset_min)
        return Appointment(
            patient_id=patient_id,
            provider_id=provider_id,
            start_at=s,
            end_at=s + timedelta(minutes=30),
            visit_type=VisitType.CONSULTATION,
        )

    db.add(appt(p1, 0))
    db.commit()
    db.add(appt(p2, 15))  # overlaps [14:00,14:30) -> rejected by the database itself
    with pytest.raises(IntegrityError, match="ex_appointments_provider_no_overlap"):
        db.commit()
    db.rollback()

    db.add(appt(p2, 30))  # back-to-back [14:30,15:00) is fine: half-open range '[)'
    db.commit()
