import uuid
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.core.config import get_settings
from app.core.deps import AdminUser, CurrentUser, DbSession
from app.llm import LLMProvider, get_llm
from app.modules.knowledge import service

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    title: str
    chunk_count: int
    embedding_model: str
    updated_at: datetime


class IngestReportOut(BaseModel):
    embedding_model: str
    added: list[str]
    updated: list[str]
    unchanged: list[str]
    removed: list[str]
    chunks_embedded: int


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(db: DbSession, _user: CurrentUser) -> list[DocumentOut]:
    return [DocumentOut.model_validate(d) for d in service.list_documents(db)]


@router.post("/reindex", response_model=IngestReportOut)
def reindex(
    db: DbSession, admin: AdminUser, llm: Annotated[LLMProvider, Depends(get_llm)]
) -> IngestReportOut:
    """Admin only: sync the knowledge base from the server's knowledge_base/ folder."""
    report = service.ingest_directory(db, Path(get_settings().knowledge_dir), llm, actor=admin)
    return IngestReportOut(**report.__dict__)
