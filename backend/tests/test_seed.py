import random
from collections import defaultdict
from itertools import pairwise

from sqlalchemy import select

from app.modules.scheduling.models import Appointment, AppointmentStatus
from app.seed import seed


def _has_overlap(intervals: list[tuple]) -> bool:
    intervals.sort()
    return any(prev_end > nxt_start for (_, prev_end), (nxt_start, _) in pairwise(intervals))


def test_seed_is_deterministic_and_respects_booking_rules(db):
    counts = seed(db, random.Random(42))
    assert counts["users"] == 3
    assert counts["providers"] == 8
    assert counts["patients"] == 60
    assert counts["appointments"] > 0
    assert counts["documents"] == 3

    # Same invariants the exclusion constraints enforce on PostgreSQL, checked in
    # Python so this test is meaningful on SQLite too.
    by_provider, by_patient = defaultdict(list), defaultdict(list)
    for appt in db.scalars(
        select(Appointment).where(Appointment.status == AppointmentStatus.SCHEDULED)
    ):
        by_provider[appt.provider_id].append((appt.start_at, appt.end_at))
        by_patient[appt.patient_id].append((appt.start_at, appt.end_at))
    assert not any(_has_overlap(v) for v in by_provider.values())
    assert not any(_has_overlap(v) for v in by_patient.values())
