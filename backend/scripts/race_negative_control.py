"""Negative control for the double-booking protections (PostgreSQL only).

Shows that the concurrency tests CAN fail: races N concurrent bookings repeatedly with each
protection present and removed, and prints how many bookings succeeded per trial.

Usage (from backend/, with `docker compose up -d db` running):
    uv run python scripts/race_negative_control.py [--trials 15]

It only ever touches the `medops_test` database and leaves it migrated to head.
"""

import argparse
import os
import sys
from collections import Counter
from pathlib import Path

TEST_URL = os.environ.setdefault(
    "MEDOPS_TEST_DATABASE_URL",
    "postgresql+psycopg://medops:medops@127.0.0.1:5433/medops_test",
)
# Set the app's own DB URL BEFORE importing anything from app/ or tests/: the engine is
# built at import time, and tests.test_concurrency imports app.core.database before
# tests.conftest gets a chance to redirect it (learning/MISTAKES.md M-008).
os.environ["MEDOPS_DATABASE_URL"] = TEST_URL
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic import command  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

import tests.test_concurrency as tc  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.modules.identity.models import Role  # noqa: E402
from app.modules.scheduling.schemas import AppointmentCreate  # noqa: E402
from tests.conftest import future_weekday_at, make_user, run_alembic  # noqa: E402

N = 5


def reset_schema() -> None:
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    run_alembic(command.upgrade, "head")


def drop_constraint(name: str) -> None:
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE appointments DROP CONSTRAINT {name}"))


def run_trials(scenario: str, trials: int) -> Counter:
    distribution: Counter = Counter()
    for _ in range(trials):
        with engine.begin() as conn:
            names = ", ".join(t.name for t in Base.metadata.sorted_tables)
            conn.execute(text(f"TRUNCATE {names} CASCADE"))
        with SessionLocal() as db:
            actor = make_user(db, "racer@test.example", Role.STAFF)
            if scenario == "patient":  # one patient, N providers
                (patient,) = tc._patients(db, 1)
                pairs = [(patient, prov) for prov in tc._providers(db, N)]
            else:  # one provider, N patients
                (provider,) = tc._providers(db, 1)
                pairs = [(pat, provider) for pat in tc._patients(db, N)]
        start = future_weekday_at(10)
        payloads = [
            AppointmentCreate(patient_id=pat, provider_id=prov, start_at=start)
            for pat, prov in pairs
        ]
        distribution[tc._race(actor.id, payloads)["booked"]] += 1
    return distribution


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trials", type=int, default=15)
    args = parser.parse_args()
    if engine.dialect.name != "postgresql" or not (
        make_url(str(engine.url)).database or ""
    ).endswith("_test"):
        sys.exit("Needs a PostgreSQL database whose name ends in _test.")

    print(f"{N} concurrent bookings per trial, {args.trials} trials. Output: {{bookings: trials}}")
    reset_schema()
    print("same patient, all protections         :", dict(run_trials("patient", args.trials)))
    drop_constraint("ex_appointments_patient_no_overlap")
    print("same patient, patient constraint DROPPED:", dict(run_trials("patient", args.trials)))
    reset_schema()
    drop_constraint("ex_appointments_provider_no_overlap")
    print("same provider, row lock only            :", dict(run_trials("provider", args.trials)))
    reset_schema()


if __name__ == "__main__":
    main()
