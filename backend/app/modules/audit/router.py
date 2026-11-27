from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.core.deps import AdminUser, DbSession
from app.modules.audit.models import AuditLog

router = APIRouter(prefix="/audit-logs", tags=["audit"])


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    actor_id: str | None
    action: str
    entity_type: str
    entity_id: str
    detail: dict[str, Any]
    created_at: datetime


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    db: DbSession,
    _admin: AdminUser,
    action: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditLogOut]:
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    return [AuditLogOut.model_validate(r) for r in db.scalars(stmt)]
