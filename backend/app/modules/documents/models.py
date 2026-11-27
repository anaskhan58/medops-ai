import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import UTCDateTime, utcnow


def _enum(cls: type[StrEnum]) -> Enum:
    return Enum(cls, native_enum=False, length=20, values_callable=lambda e: [m.value for m in e])


class DocumentType(StrEnum):
    REFERRAL = "referral"
    INSURANCE = "insurance"
    CONTACT_UPDATE = "contact_update"
    UNKNOWN = "unknown"


class DocumentStatus(StrEnum):
    NEEDS_REVIEW = "needs_review"  # every document waits for a human
    APPROVED = "approved"
    REJECTED = "rejected"


class Document(Base):
    """An uploaded administrative document (SYNTHETIC text only) and what was extracted."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    filename: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)  # duplicate-upload guard
    text: Mapped[str] = mapped_column(Text)
    doc_type: Mapped[DocumentType] = mapped_column(_enum(DocumentType))
    classified_by: Mapped[str] = mapped_column(String(10))  # rules | llm | none
    # {field: {"value", "raw", "source": rules|llm|reviewer, "valid": bool, "note"}}
    fields: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    match_method: Mapped[str] = mapped_column(
        String(20)
    )  # mrn+dob | mrn | name+dob | ambiguous | conflict | none
    candidate_patient_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    patient_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("patients.id"))
    # Validation-based indicator (high/medium/low) with reasons - NOT a calibrated probability.
    confidence: Mapped[str] = mapped_column(String(10))
    confidence_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[DocumentStatus] = mapped_column(
        _enum(DocumentStatus), default=DocumentStatus.NEEDS_REVIEW, index=True
    )
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    review_note: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
