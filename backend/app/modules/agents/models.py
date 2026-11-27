import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Enum, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import UTCDateTime, utcnow


class ProposalStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    FAILED = "failed"  # confirmation attempted but the booking rules refused it


class AgentProposal(Base):
    """An action an agent wants to take, waiting for a human decision.

    Agents never write appointments directly. They store a proposal; a person
    confirms it, and only then does the normal booking service run.
    """

    __tablename__ = "agent_proposals"
    __table_args__ = (Index("ix_agent_proposals_owner_status", "created_by_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(40))  # "book_appointment"
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)  # validated AppointmentCreate fields
    summary: Mapped[str] = mapped_column(String(300))
    status: Mapped[ProposalStatus] = mapped_column(
        Enum(
            ProposalStatus,
            native_enum=False,
            length=20,
            values_callable=lambda e: [m.value for m in e],
        ),
        default=ProposalStatus.PENDING,
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("appointments.id"))
    error: Mapped[str | None] = mapped_column(String(300))
