import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.core.deps import DbSession, OpsUser, ai_rate_limit
from app.llm import LLMProvider, get_llm
from app.modules.documents import service
from app.modules.documents.models import Document, DocumentStatus, DocumentType
from app.modules.patients.models import Patient

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=20, max_length=20_000)


class ExtractedField(BaseModel):
    value: str | None
    raw: str | None
    source: str
    valid: bool
    note: str | None


class MatchedPatient(BaseModel):
    id: uuid.UUID
    mrn: str
    first_name: str
    last_name: str
    date_of_birth: str

    @classmethod
    def of(cls, p: Patient) -> "MatchedPatient":
        return cls(
            id=p.id,
            mrn=p.mrn,
            first_name=p.first_name,
            last_name=p.last_name,
            date_of_birth=p.date_of_birth.isoformat(),
        )


class IntakeDocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    doc_type: DocumentType
    status: DocumentStatus
    confidence: str
    match_method: str
    llm_calls: int
    created_at: datetime


class IntakeDocumentOut(IntakeDocumentSummary):
    classified_by: str
    text: str
    fields: dict[str, ExtractedField]
    confidence_reasons: list[str]
    patient: MatchedPatient | None
    candidates: list[MatchedPatient]
    reviewed_at: datetime | None
    review_note: str | None


class DocumentApproveRequest(BaseModel):
    patient_id: uuid.UUID
    fields: dict[str, str] = {}  # reviewer corrections; re-validated server-side
    doc_type: DocumentType | None = None


class DocumentRejectRequest(BaseModel):
    note: str = Field(min_length=3, max_length=300)


def _out(db, doc: Document) -> IntakeDocumentOut:
    ids = [uuid.UUID(i) for i in doc.candidate_patient_ids]
    candidates = list(db.scalars(select(Patient).where(Patient.id.in_(ids)))) if ids else []
    patient = db.get(Patient, doc.patient_id) if doc.patient_id else None
    return IntakeDocumentOut(
        **IntakeDocumentSummary.model_validate(doc).model_dump(),
        classified_by=doc.classified_by,
        text=doc.text,
        fields={k: ExtractedField(**v) for k, v in doc.fields.items()},
        confidence_reasons=doc.confidence_reasons,
        patient=MatchedPatient.of(patient) if patient else None,
        candidates=[MatchedPatient.of(p) for p in candidates],
        reviewed_at=doc.reviewed_at,
        review_note=doc.review_note,
    )


@router.post(
    "",
    response_model=IntakeDocumentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(ai_rate_limit)],
)
def upload(
    body: DocumentUploadRequest,
    db: DbSession,
    user: OpsUser,
    llm: Annotated[LLMProvider, Depends(get_llm)],
) -> IntakeDocumentOut:
    """Classify and extract a (synthetic, plain-text) document. It always lands in review."""
    return _out(db, service.upload(db, body.filename, body.text, llm, user))


@router.get("", response_model=list[IntakeDocumentSummary])
def list_documents(
    db: DbSession,
    _user: OpsUser,
    status_: Annotated[DocumentStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[IntakeDocumentSummary]:
    return [
        IntakeDocumentSummary.model_validate(d) for d in service.list_documents(db, status_, limit)
    ]


@router.get("/{document_id}", response_model=IntakeDocumentOut)
def get_document(document_id: uuid.UUID, db: DbSession, _user: OpsUser) -> IntakeDocumentOut:
    return _out(db, service.get_document(db, document_id))


@router.post("/{document_id}/approve", response_model=IntakeDocumentOut)
def approve(
    document_id: uuid.UUID, body: DocumentApproveRequest, db: DbSession, user: OpsUser
) -> IntakeDocumentOut:
    doc = service.approve(db, document_id, body.patient_id, body.fields, body.doc_type, user)
    return _out(db, doc)


@router.post("/{document_id}/reject", response_model=IntakeDocumentOut)
def reject(
    document_id: uuid.UUID, body: DocumentRejectRequest, db: DbSession, user: OpsUser
) -> IntakeDocumentOut:
    return _out(db, service.reject(db, document_id, body.note, user))
