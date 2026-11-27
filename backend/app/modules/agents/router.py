import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import CurrentUser, DbSession, ai_rate_limit
from app.llm import LLMProvider, get_llm
from app.modules.agents import service
from app.modules.agents.models import ProposalStatus
from app.modules.agents.schemas import AgentRequest, AgentResponse, ProposalOut

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/chat", response_model=AgentResponse, dependencies=[Depends(ai_rate_limit)])
def chat(
    body: AgentRequest,
    db: DbSession,
    user: CurrentUser,
    llm: Annotated[LLMProvider, Depends(get_llm)],
) -> AgentResponse:
    """Route a staff message to the scheduling, analytics or knowledge agent.

    Bookings are never made here: the scheduling agent returns a *proposal* that must be
    confirmed with POST /agents/proposals/{id}/confirm.
    """
    return service.run_agent(db, body.message, llm, user)


@router.get("/proposals", response_model=list[ProposalOut])
def list_proposals(
    db: DbSession,
    user: CurrentUser,
    status: Annotated[ProposalStatus | None, Query()] = None,
) -> list[ProposalOut]:
    return [ProposalOut.model_validate(p) for p in service.list_proposals(db, user, status)]


@router.post("/proposals/{proposal_id}/confirm", response_model=ProposalOut)
def confirm(proposal_id: uuid.UUID, db: DbSession, user: CurrentUser) -> ProposalOut:
    """Human approval: books via the normal scheduling service (all rules re-checked)."""
    return ProposalOut.model_validate(service.confirm_proposal(db, proposal_id, user))


@router.post("/proposals/{proposal_id}/reject", response_model=ProposalOut)
def reject(proposal_id: uuid.UUID, db: DbSession, user: CurrentUser) -> ProposalOut:
    return ProposalOut.model_validate(service.reject_proposal(db, proposal_id, user))
