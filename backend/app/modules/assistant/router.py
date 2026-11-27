from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.deps import CurrentUser, DbSession, ai_rate_limit
from app.llm import LLMProvider, get_llm
from app.modules.assistant import service
from app.modules.assistant.schemas import AskRequest, AskResponse

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post("/ask", response_model=AskResponse, dependencies=[Depends(ai_rate_limit)])
def ask(
    body: AskRequest,
    db: DbSession,
    user: CurrentUser,
    llm: Annotated[LLMProvider, Depends(get_llm)],
) -> AskResponse:
    """Answer an administrative question from the clinic's policy documents, with citations.

    Clinical and emergency questions are refused before any model call.
    """
    return service.ask(db, body.question, llm, user)
