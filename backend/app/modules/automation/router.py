import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.deps import AdminUser, DbSession, OpsUser
from app.core.errors import BusinessRuleError, NotFoundError
from app.core.events import DomainEvent, event_bus
from app.core.types import utcnow
from app.modules.automation.models import OutboxEvent, OutboxStatus, Task, TaskStatus
from app.modules.automation.worker import process_batch

tasks_router = APIRouter(prefix="/tasks", tags=["automation"])
automation_router = APIRouter(prefix="/automation", tags=["automation"])


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    title: str
    details: str
    status: TaskStatus
    priority: str
    patient_id: uuid.UUID | None
    appointment_id: uuid.UUID | None
    document_id: uuid.UUID | None
    assignee_id: uuid.UUID | None
    due_at: datetime | None
    created_at: datetime
    completed_at: datetime | None


class TaskUpdate(BaseModel):
    status: Literal["open", "in_progress", "done", "cancelled"] | None = None
    assign_to_me: bool = False


class OutboxEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    entity_type: str
    entity_id: str
    status: OutboxStatus
    attempts: int
    next_attempt_at: datetime
    last_error: str | None
    occurred_at: datetime
    processed_at: datetime | None


class OutboxSummary(BaseModel):
    counts: dict[str, int]
    events: list[OutboxEventOut]


class RunResult(BaseModel):
    processed: int
    retried: int
    failed: int
    errors: list[str]


@tasks_router.get("", response_model=list[TaskOut])
def list_tasks(
    db: DbSession,
    _user: OpsUser,
    status: Annotated[TaskStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[TaskOut]:
    stmt = select(Task).order_by(
        Task.status, Task.due_at.is_(None), Task.due_at, Task.created_at.desc()
    )
    if status:
        stmt = stmt.where(Task.status == status)
    return [TaskOut.model_validate(t) for t in db.scalars(stmt.limit(limit))]


@tasks_router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: uuid.UUID, body: TaskUpdate, db: DbSession, user: OpsUser) -> TaskOut:
    # Row lock: two people clicking "done" at once can't both pass the status check.
    task = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
    if task is None:
        raise NotFoundError("task not found")
    changes: dict[str, Any] = {}
    if body.assign_to_me:
        task.assignee_id = user.id
        changes["assignee"] = "self"
    if body.status and body.status != task.status.value:
        if task.status in (TaskStatus.DONE, TaskStatus.CANCELLED):
            raise BusinessRuleError(f"task is already {task.status.value}")
        task.status = TaskStatus(body.status)
        changes["status"] = body.status
        if task.status == TaskStatus.DONE:
            task.completed_at = utcnow()
            task.completed_by_id = user.id
    event_bus.publish(
        db, DomainEvent("task.updated", "task", str(task.id), str(user.id), payload=changes)
    )
    db.commit()
    return TaskOut.model_validate(task)


@automation_router.get("/outbox", response_model=OutboxSummary)
def outbox(
    db: DbSession,
    _admin: AdminUser,
    status: Annotated[OutboxStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> OutboxSummary:
    counts = dict(
        db.execute(select(OutboxEvent.status, func.count()).group_by(OutboxEvent.status)).all()
    )
    stmt = select(OutboxEvent).order_by(OutboxEvent.created_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(OutboxEvent.status == status)
    return OutboxSummary(
        counts={s.value: counts.get(s, 0) for s in OutboxStatus},
        events=[OutboxEventOut.model_validate(e) for e in db.scalars(stmt)],
    )


@automation_router.post("/run", response_model=RunResult)
def run_now(_admin: AdminUser) -> RunResult:
    """Process due events now (the background worker does this continuously)."""
    result = process_batch(SessionLocal, limit=100)
    return RunResult(**result.__dict__)


@automation_router.post("/outbox/{event_id}/retry", response_model=OutboxEventOut)
def retry(event_id: uuid.UUID, db: DbSession, admin: AdminUser) -> OutboxEventOut:
    """Move a failed event back to pending (after the cause has been fixed)."""
    event = db.scalar(select(OutboxEvent).where(OutboxEvent.id == event_id).with_for_update())
    if event is None:
        raise NotFoundError("event not found")
    if event.status != OutboxStatus.FAILED:
        raise BusinessRuleError("only failed events can be retried")
    event.status = OutboxStatus.PENDING
    event.attempts = 0
    event.next_attempt_at = utcnow()
    event_bus.publish(
        db, DomainEvent("outbox.retried", "outbox_event", str(event.id), str(admin.id))
    )
    db.commit()
    return OutboxEventOut.model_validate(event)
