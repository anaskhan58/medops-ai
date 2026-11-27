"""Document intake: extract -> match patient -> assess -> human review -> apply."""

import hashlib
import re
import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, ConflictError, NotFoundError
from app.core.events import DomainEvent, event_bus
from app.core.types import utcnow
from app.llm.base import LLMProvider
from app.modules.agents.context import CountingLLM
from app.modules.documents.extraction import (
    FIELDS_BY_TYPE,
    REQUIRED,
    Extraction,
    FieldValue,
    extract,
    normalise,
)
from app.modules.documents.models import Document, DocumentStatus, DocumentType
from app.modules.identity.models import User
from app.modules.patients import service as patients
from app.modules.patients.models import Patient
from app.modules.patients.schemas import PatientUpdate

MATCHED = ("mrn+dob", "mrn", "name+dob")


def _value(fields: dict, name: str) -> str | None:
    f = fields.get(name)
    return f.value if isinstance(f, FieldValue) and f.valid else None


def _name_tokens(name: str) -> list[str]:
    return re.findall(r"[a-z'\-]+", name.lower())


def _name_matches(patient: Patient, name: str) -> bool:
    full = f"{patient.first_name} {patient.last_name}".lower().split()
    return all(t in full for t in _name_tokens(name))


def match_patient(db: Session, fields: dict) -> tuple[str, list[Patient]]:
    """Identify the patient. Never auto-matches on a name alone (too ambiguous).

    mrn+dob   MRN found and the date of birth agrees (strongest)
    mrn       MRN found, no DOB in the document to cross-check
    name+dob  no MRN; exactly one patient with that name and DOB
    conflict  MRN found but DOB or name disagrees -> a human must decide
    ambiguous several candidates
    none      no candidate
    """
    mrn, dob, name = (
        _value(fields, "mrn"),
        _value(fields, "date_of_birth"),
        _value(fields, "patient_name"),
    )
    if mrn:
        patient = db.scalar(select(Patient).where(Patient.mrn == mrn))
        if patient:
            if (dob and patient.date_of_birth.isoformat() != dob) or (
                name and not _name_matches(patient, name)
            ):
                return "conflict", [patient]
            return ("mrn+dob" if dob else "mrn"), [patient]
    if name and dob:
        tokens = _name_tokens(name)
        candidates = db.scalars(
            select(Patient).where(
                func.lower(Patient.last_name) == tokens[-1],
                Patient.date_of_birth == date.fromisoformat(dob),
            )
        ).all()
        candidates = [p for p in candidates if _name_matches(p, name)]
        if len(candidates) == 1:
            return "name+dob", candidates
        if candidates:
            return "ambiguous", list(candidates)
    return "none", []


def assess(extraction: Extraction, method: str) -> tuple[str, list[str]]:
    """Validation-based confidence INDICATOR (high/medium/low) with human-readable reasons.

    This is a checklist outcome, not a probability: it has not been calibrated against
    labelled outcomes, so "high" does not mean "95% likely correct". It only summarises
    which checks passed. Every document still goes to human review.
    """
    reasons: list[str] = []
    level = "high"
    fields = extraction.fields

    def lower(to: str, why: str) -> None:
        nonlocal level
        reasons.append(why)
        if to == "low" or (to == "medium" and level == "high"):
            level = to

    if extraction.suspicious:
        lower("low", "document contains instruction-like text (possible prompt injection)")
    if extraction.doc_type == DocumentType.UNKNOWN:
        lower("low", "document type not recognised")
    if extraction.classified_by == "llm":
        lower("medium", "document type chosen by the language model")
    for name in REQUIRED[extraction.doc_type]:
        if name not in fields:
            lower("low", f"required field missing: {name}")
        elif not fields[name].valid:
            lower("low", f"required field invalid: {name} ({fields[name].note})")
    if extraction.doc_type == DocumentType.CONTACT_UPDATE and not (
        _value(fields, "new_phone") or _value(fields, "new_email")
    ):
        lower("low", "no valid new phone or email")
    for name, f in fields.items():
        if name not in REQUIRED[extraction.doc_type] and not f.valid:
            lower("medium", f"optional field invalid: {name} ({f.note})")
        if f.source == "llm":
            lower("medium", f"{name} extracted by the language model")
    if method in ("none", "ambiguous", "conflict"):
        lower("low", f"patient match: {method}")
    elif method in ("mrn", "name+dob"):
        lower("medium", f"patient matched by {method} only")
    if not reasons:
        reasons.append("all required fields valid; MRN and date of birth agree with the record")
    return level, reasons


def upload(db: Session, filename: str, text: str, llm: LLMProvider, actor: User) -> Document:
    normalised = text.replace("\r\n", "\n").strip()
    digest = hashlib.sha256(normalised.encode("utf-8")).hexdigest()
    existing = db.scalar(select(Document.id).where(Document.sha256 == digest))
    if existing:
        raise ConflictError(f"this document was already uploaded (id {existing})")

    counting = CountingLLM(llm)
    extraction = extract(normalised, counting, utcnow().date())
    method, candidates = match_patient(db, extraction.fields)
    level, reasons = assess(extraction, method)
    doc = Document(
        filename=filename,
        sha256=digest,
        text=normalised,
        doc_type=extraction.doc_type,
        classified_by=extraction.classified_by,
        fields={k: v.as_dict() for k, v in extraction.fields.items()},
        match_method=method,
        candidate_patient_ids=[str(p.id) for p in candidates],
        patient_id=candidates[0].id if method in MATCHED else None,
        confidence=level,
        confidence_reasons=reasons + extraction.notes,
        llm_calls=counting.calls,
        uploaded_by_id=actor.id,
    )
    db.add(doc)
    db.flush()
    event_bus.publish(
        db,
        DomainEvent(
            "document.processed",
            "document",
            str(doc.id),
            str(actor.id),
            payload={"doc_type": doc.doc_type.value, "confidence": level, "match": method},
        ),
    )
    db.commit()  # document + audit row + outbox row: one transaction
    return doc


def get_document(db: Session, document_id: uuid.UUID, *, lock: bool = False) -> Document:
    stmt = select(Document).where(Document.id == document_id)
    doc = db.scalar(stmt.with_for_update() if lock else stmt)
    if doc is None:
        raise NotFoundError("document not found")
    return doc


def list_documents(db: Session, status: DocumentStatus | None, limit: int) -> list[Document]:
    stmt = select(Document).order_by(Document.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(Document.status == status)
    return list(db.scalars(stmt))


def approve(
    db: Session,
    document_id: uuid.UUID,
    patient_id: uuid.UUID,
    overrides: dict[str, str],
    doc_type: DocumentType | None,
    actor: User,
) -> Document:
    """Human approval. Re-validates everything, applies the effect, all in one transaction."""
    doc = get_document(db, document_id, lock=True)  # FOR UPDATE: no double approval
    if doc.status != DocumentStatus.NEEDS_REVIEW:
        raise ConflictError(f"document is already {doc.status.value}")
    if doc_type is not None:
        doc.doc_type = doc_type
    if doc.doc_type == DocumentType.UNKNOWN:
        raise BusinessRuleError("choose a document type before approving")
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise NotFoundError("patient not found")

    allowed = FIELDS_BY_TYPE[doc.doc_type]
    fields = {k: v for k, v in doc.fields.items() if k in allowed}
    today = utcnow().date()
    for name, raw in overrides.items():
        if name not in allowed:
            raise BusinessRuleError(
                f"field {name!r} does not apply to a {doc.doc_type.value} document"
            )
        value, valid, note = normalise(name, raw, today)
        if not valid:
            raise BusinessRuleError(f"{name}: {note}")
        fields[name] = FieldValue(value, raw, "reviewer", True, note).as_dict()
    problems = [n for n in REQUIRED[doc.doc_type] if not (fields.get(n) or {}).get("valid")]
    if doc.doc_type == DocumentType.CONTACT_UPDATE and not any(
        (fields.get(n) or {}).get("valid") for n in ("new_phone", "new_email")
    ):
        problems.append("new_phone or new_email")
    if problems:
        raise BusinessRuleError(f"cannot approve: missing or invalid {', '.join(problems)}")

    if doc.doc_type == DocumentType.CONTACT_UPDATE:
        update = {}
        if (fields.get("new_phone") or {}).get("valid"):
            update["phone"] = fields["new_phone"]["value"]
        if (fields.get("new_email") or {}).get("valid"):
            update["email"] = fields["new_email"]["value"]
        patients.update_patient(db, patient.id, PatientUpdate(**update), actor, commit=False)

    doc.fields = fields
    doc.patient_id = patient.id
    doc.status = DocumentStatus.APPROVED
    doc.reviewed_by_id = actor.id
    doc.reviewed_at = utcnow()
    event_bus.publish(
        db,
        DomainEvent("document.approved", "document", str(doc.id), str(actor.id),
                    payload={"doc_type": doc.doc_type.value, "overridden": sorted(overrides)}),
    )  # fmt: skip
    db.commit()
    return doc


def reject(db: Session, document_id: uuid.UUID, note: str, actor: User) -> Document:
    doc = get_document(db, document_id, lock=True)
    if doc.status != DocumentStatus.NEEDS_REVIEW:
        raise ConflictError(f"document is already {doc.status.value}")
    doc.status = DocumentStatus.REJECTED
    doc.review_note = note[:300]
    doc.reviewed_by_id = actor.id
    doc.reviewed_at = utcnow()
    event_bus.publish(db, DomainEvent("document.rejected", "document", str(doc.id), str(actor.id)))
    db.commit()
    return doc
