import secrets
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.events import DomainEvent, event_bus
from app.modules.identity.models import User
from app.modules.patients.models import Patient
from app.modules.patients.schemas import PatientCreate, PatientUpdate


def _new_mrn(db: Session) -> str:
    # 8 hex chars = 4.3 billion values; retry on the (rare) collision.
    while True:
        mrn = f"MRN-{secrets.token_hex(4).upper()}"
        if db.scalar(select(Patient.id).where(Patient.mrn == mrn)) is None:
            return mrn


def get_patient(db: Session, patient_id: uuid.UUID) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise NotFoundError("patient not found")
    return patient


def list_patients(db: Session, q: str | None, limit: int, offset: int) -> tuple[list[Patient], int]:
    stmt = select(Patient)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Patient.first_name.ilike(like),
                Patient.last_name.ilike(like),
                Patient.mrn.ilike(like),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Patient.last_name, Patient.first_name, Patient.id).limit(limit).offset(offset)
    )
    return list(rows), total


def create_patient(db: Session, data: PatientCreate, actor: User) -> Patient:
    patient = Patient(mrn=_new_mrn(db), **data.model_dump())
    db.add(patient)
    db.flush()
    event_bus.publish(
        db,
        DomainEvent("patient.created", "patient", str(patient.id), str(actor.id)),
    )
    db.commit()
    return patient


def update_patient(
    db: Session, patient_id: uuid.UUID, data: PatientUpdate, actor: User, *, commit: bool = True
) -> Patient:
    """`commit=False` lets document approval update the patient atomically with itself."""
    patient = get_patient(db, patient_id)
    changes = data.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(patient, field, value)
    db.flush()
    event_bus.publish(
        db,
        DomainEvent(
            "patient.updated",
            "patient",
            str(patient.id),
            str(actor.id),
            payload={"fields": sorted(changes)},  # field names only, never values (PII)
        ),
    )
    if commit:
        db.commit()
    return patient
