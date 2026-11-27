"""Generate a deterministic SYNTHETIC demo dataset.

Usage:  uv run alembic upgrade head      # schema first
        uv run python -m app.seed [--reset]

All names are invented combinations; no real patient data is used.
Demo login password comes from MEDOPS_SEED_PASSWORD (see .env.example).
"""

import argparse
import os
import random
import sys
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

import app.main  # noqa: F401  (registers models + event handlers: audit, outbox)
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.core.types import utcnow
from app.llm.mock import MockLLMProvider
from app.modules.documents import service as documents
from app.modules.identity.models import Role, User
from app.modules.patients.models import Patient
from app.modules.scheduling.models import Appointment, AppointmentStatus, Provider, VisitType

FIRST = [
    "Aarav",
    "Maya",
    "Liam",
    "Zara",
    "Noah",
    "Isha",
    "Omar",
    "Elena",
    "Kabir",
    "Sofia",
    "Ravi",
    "Hana",
    "Leo",
    "Amara",
    "Yusuf",
    "Mei",
    "Arjun",
    "Nora",
    "Theo",
    "Priya",
]
LAST = [
    "Sharma",
    "Okafor",
    "Lindqvist",
    "Haddad",
    "Tanaka",
    "Moreau",
    "Iyer",
    "Novak",
    "Castillo",
    "Mensah",
    "Kowalski",
    "Rahman",
    "Silva",
    "Brennan",
    "Kapoor",
    "Adeyemi",
]
PROVIDERS = [
    ("Dr. Anika Rao", "Family Medicine", "Primary Care"),
    ("Dr. Samuel Price", "Internal Medicine", "Primary Care"),
    ("Dr. Leila Nasser", "Cardiology", "Specialty Clinics"),
    ("Dr. Victor Huang", "Dermatology", "Specialty Clinics"),
    ("Dr. Grace Obi", "Pediatrics", "Women & Children"),
    ("Dr. Mateo Ruiz", "Orthopedics", "Surgical Clinics"),
    ("Nurse Practitioner Jo Park", "Vaccination Clinic", "Preventive Care"),
    ("Dr. Fatima Zahra", "Endocrinology", "Specialty Clinics"),
]


def _users(db: Session, password: str) -> None:
    for email, name, role in [
        ("admin@example.com", "Avery Admin", Role.ADMIN),
        ("staff@example.com", "Sam Staff", Role.STAFF),
        ("provider@example.com", "Dr. Pat Provider", Role.PROVIDER),
    ]:
        db.add(
            User(email=email, full_name=name, role=role, hashed_password=hash_password(password))
        )


def seed(db: Session, rng: random.Random) -> dict[str, int]:
    password = os.environ.get("MEDOPS_SEED_PASSWORD", "MedOps-Demo-2026")
    _users(db, password)
    providers = [Provider(full_name=n, specialty=s, department=d) for n, s, d in PROVIDERS]
    db.add_all(providers)

    patients = []
    for i in range(60):
        dob = date(1940, 1, 1) + timedelta(days=rng.randint(0, 365 * 80))
        first, last = rng.choice(FIRST), rng.choice(LAST)
        patients.append(
            Patient(
                mrn=f"MRN-{i + 1:08d}",
                first_name=first,
                last_name=last,
                date_of_birth=dob,
                phone=f"+1-555-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}",
                email=f"{first.lower()}.{last.lower()}{i}@example.com",
            )
        )
    db.add_all(patients)
    db.flush()

    s = get_settings()
    today = utcnow().date()
    appointments = []
    patient_slots: set[tuple] = set()
    for day_offset in range(-14, 15):
        day = today + timedelta(days=day_offset)
        if day.weekday() >= 5:
            continue
        for provider in providers:
            # Each provider gets a few non-overlapping 30-min slots per day.
            hours = rng.sample(range(s.clinic_open_hour, s.clinic_close_hour), k=rng.randint(1, 4))
            for hour in hours:
                start = datetime.combine(day, time(hour=hour), tzinfo=UTC)
                if day_offset < 0 or start < utcnow():
                    status = rng.choices(
                        [
                            AppointmentStatus.COMPLETED,
                            AppointmentStatus.NO_SHOW,
                            AppointmentStatus.CANCELLED,
                        ],
                        weights=[80, 10, 10],
                    )[0]
                else:
                    status = rng.choices(
                        [AppointmentStatus.SCHEDULED, AppointmentStatus.CANCELLED], weights=[92, 8]
                    )[0]
                # Keep the data consistent with booking rules: no patient double-booked.
                patient = rng.choice(patients)
                while (patient.id, start) in patient_slots:
                    patient = rng.choice(patients)
                patient_slots.add((patient.id, start))
                appointments.append(
                    Appointment(
                        patient_id=patient.id,
                        provider_id=provider.id,
                        start_at=start,
                        end_at=start + timedelta(minutes=30),
                        status=status,
                        visit_type=rng.choice(list(VisitType)),
                    )
                )
    db.add_all(appointments)
    db.commit()
    docs = _documents(db, patients[:3])
    return {
        "users": 3,
        "providers": len(providers),
        "patients": len(patients),
        "appointments": len(appointments),
        "documents": docs,
    }


def _documents(db: Session, patients: list[Patient]) -> int:
    """Three synthetic inbox documents, processed by the real pipeline (rules only).

    They go through documents.upload, so they also land in the outbox: run the worker
    (or Automation > Run now) to see the review tasks appear.
    """
    a, b, c = patients
    staff = db.scalar(select(User).where(User.role == Role.STAFF))
    samples = [
        (
            "referral-dermatology.txt",
            "REFERRAL LETTER\n"
            f"Patient name: {a.first_name} {a.last_name}\n"
            f"Date of birth: {a.date_of_birth:%d %B %Y}\n"
            f"MRN: {a.mrn}\n"
            "Referring clinician: Dr. Leon Hart (synthetic)\n"
            "Requested specialty: Dermatology\n"
            "Urgency: routine\n",
        ),
        (
            "insurance-card.txt",
            "Insurance coverage details\n"
            f"Patient name: {b.first_name} {b.last_name}\n"
            f"Date of birth: {b.date_of_birth.isoformat()}\n"
            "Insurer: Northwind Health Mutual (synthetic)\n"
            "Member ID: NWH-558812\n"
            "Valid until: 31 December 2027\n",
        ),
        (
            "contact-change.txt",
            "Change of contact details\n"
            f"Patient name: {c.first_name} {c.last_name}\n"
            f"MRN: {c.mrn}\n"
            "New phone: +1 555 0100 777\n",
        ),
    ]
    for filename, text in samples:
        documents.upload(db, filename, text, MockLLMProvider(), staff)
    return len(samples)


def _delete_all_rows(db: Session) -> None:
    """Empty every table (children first). The schema itself belongs to Alembic."""
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic MedOps data")
    parser.add_argument("--reset", action="store_true", help="delete all existing rows first")
    args = parser.parse_args()
    with SessionLocal() as db:
        try:
            has_users = db.scalar(select(func.count(User.id)))
        except DBAPIError:
            sys.exit("Schema not found. Run `uv run alembic upgrade head` first.")
        if has_users and not args.reset:
            print("Database already has users; run with --reset to reseed.")
            return
        if args.reset:
            _delete_all_rows(db)
        counts = seed(db, random.Random(42))
    print(f"Seeded synthetic data into {engine.dialect.name}: {counts}")


if __name__ == "__main__":
    main()
