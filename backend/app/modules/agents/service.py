"""Agent runs and human-in-the-loop decisions on proposals."""

import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import (
    BusinessRuleError,
    ConflictError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
)
from app.core.events import DomainEvent, event_bus
from app.core.types import utcnow
from app.llm.base import LLMProvider
from app.modules.agents.context import AgentContext, CountingLLM
from app.modules.agents.graph import AGENT_GRAPH
from app.modules.agents.models import AgentProposal, ProposalStatus
from app.modules.agents.schemas import AgentResponse, ProposalOut, TraceStep
from app.modules.identity.models import Role, User
from app.modules.scheduling import service as scheduling
from app.modules.scheduling.schemas import AppointmentCreate


def run_agent(db: Session, message: str, llm: LLMProvider, user: User) -> AgentResponse:
    started = time.perf_counter()
    counting = CountingLLM(llm)
    ctx = AgentContext(db=db, llm=counting, user=user, now=utcnow())
    state = AGENT_GRAPH.invoke({"message": message, "trace": []}, context=ctx)

    outcome = state["outcome"]
    response = AgentResponse(
        run_id=uuid.uuid4(),
        intent=state["intent"],
        route_source=state["route_source"],
        status=outcome.status,
        reply=outcome.reply,
        proposal=ProposalOut.model_validate(outcome.proposal) if outcome.proposal else None,
        options=outcome.options,
        table=outcome.table,
        sources=outcome.sources,
        trace=[TraceStep(**t) for t in state["trace"]],
        llm_calls=counting.calls,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
    # Audit metadata only - never the message text (it may contain patient details).
    event_bus.publish(
        db,
        DomainEvent(
            "agent.run",
            "agent_run",
            str(response.run_id),
            str(user.id),
            payload={
                "intent": response.intent,
                "route_source": response.route_source,
                "status": response.status,
                "llm_calls": response.llm_calls,
                "proposal_id": str(response.proposal.id) if response.proposal else None,
            },
        ),
    )
    db.commit()
    return response


def list_proposals(db: Session, user: User, status: ProposalStatus | None) -> list[AgentProposal]:
    stmt = select(AgentProposal).where(AgentProposal.created_by_id == user.id)
    if status:
        stmt = stmt.where(AgentProposal.status == status)
    return list(db.scalars(stmt.order_by(AgentProposal.created_at.desc()).limit(20)))


def _lock_own_proposal(db: Session, proposal_id: uuid.UUID, user: User) -> AgentProposal:
    """Row lock (FOR UPDATE on PostgreSQL) so two confirm clicks can't both execute."""
    proposal = db.scalar(
        select(AgentProposal).where(AgentProposal.id == proposal_id).with_for_update()
    )
    # Someone else's proposal is reported as missing, not forbidden: don't reveal it exists.
    if proposal is None or (proposal.created_by_id != user.id and user.role != Role.ADMIN):
        raise NotFoundError("proposal not found")
    return proposal


def _decide(
    db: Session, proposal: AgentProposal, status: ProposalStatus, user: User, **payload
) -> None:
    proposal.status = status
    proposal.decided_at = utcnow()
    event_bus.publish(
        db,
        DomainEvent(
            f"agent.proposal.{status.value}",
            "agent_proposal",
            str(proposal.id),
            str(user.id),
            payload=payload,
        ),
    )


def confirm_proposal(db: Session, proposal_id: uuid.UUID, user: User) -> AgentProposal:
    if user.role not in (Role.ADMIN, Role.STAFF):
        raise PermissionDeniedError("your role cannot book appointments")
    proposal = _lock_own_proposal(db, proposal_id, user)
    if proposal.status != ProposalStatus.PENDING:
        raise ConflictError(f"this proposal is already {proposal.status.value}")
    if proposal.expires_at <= utcnow():
        _decide(db, proposal, ProposalStatus.EXPIRED, user)
        db.commit()
        raise BusinessRuleError("this proposal has expired - ask the agent again")
    if proposal.kind != "book_appointment":
        raise BusinessRuleError(f"unsupported proposal kind {proposal.kind!r}")

    data = AppointmentCreate.model_validate(proposal.payload)
    try:
        # Same service, same rules, same locks and DB constraints as a manual booking.
        # commit=False: the appointment and the proposal update commit together.
        appointment = scheduling.book_appointment(db, data, user, commit=False)
    except DomainError as exc:
        db.rollback()
        proposal = db.get(AgentProposal, proposal_id)
        proposal.error = exc.message[:300]
        _decide(db, proposal, ProposalStatus.FAILED, user, reason=exc.message[:120])
        db.commit()
        raise
    proposal.appointment_id = appointment.id
    _decide(db, proposal, ProposalStatus.CONFIRMED, user, appointment_id=str(appointment.id))
    db.commit()
    return proposal


def reject_proposal(db: Session, proposal_id: uuid.UUID, user: User) -> AgentProposal:
    proposal = _lock_own_proposal(db, proposal_id, user)
    if proposal.status != ProposalStatus.PENDING:
        raise ConflictError(f"this proposal is already {proposal.status.value}")
    _decide(db, proposal, ProposalStatus.REJECTED, user)
    db.commit()
    return proposal
