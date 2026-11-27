"""Outbox worker: claim -> handle -> mark done, one event per transaction.

Concurrency: rows are claimed with SELECT ... FOR UPDATE SKIP LOCKED (PostgreSQL), so
several workers can run in parallel without taking the same event. The row stays locked
while its handlers run, and "handlers' writes + status=done" commit together.

Failure: the transaction is rolled back (handlers' partial writes vanish), then the
failure is recorded on the event with exponential backoff; after MAX_ATTEMPTS it moves to
status=failed for a human to inspect and retry. If the process dies mid-event, the
rollback leaves the event pending and another worker picks it up later - hence
AT-LEAST-ONCE delivery; idempotent handlers make the effects EFFECTIVELY-ONCE.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.types import utcnow
from app.modules.automation.models import OutboxEvent, OutboxStatus
from app.modules.automation.rules import handle_event

log = logging.getLogger("medops.worker")

MAX_ATTEMPTS = 5
BASE_BACKOFF_SECONDS = 5
MAX_BACKOFF_SECONDS = 300


def backoff(attempts: int) -> timedelta:
    """5 s, 10 s, 20 s, 40 s, ... capped at 5 minutes."""
    return timedelta(seconds=min(BASE_BACKOFF_SECONDS * 2 ** (attempts - 1), MAX_BACKOFF_SECONDS))


@dataclass
class BatchResult:
    processed: int = 0
    retried: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)


def _claim(db: Session, now: datetime) -> OutboxEvent | None:
    return db.scalar(
        select(OutboxEvent)
        .where(OutboxEvent.status == OutboxStatus.PENDING, OutboxEvent.next_attempt_at <= now)
        .order_by(OutboxEvent.created_at, OutboxEvent.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )


def _record_failure(
    session_factory: Callable[[], Session], event_id, error: str, now: datetime
) -> str:
    """New transaction: re-lock the event and count the failed attempt."""
    with session_factory() as db:
        event = db.scalar(select(OutboxEvent).where(OutboxEvent.id == event_id).with_for_update())
        if event is None or event.status != OutboxStatus.PENDING:
            db.rollback()
            return "skipped"  # another worker already handled it in the meantime
        event.attempts += 1
        event.last_error = error[:500]
        if event.attempts >= MAX_ATTEMPTS:
            event.status = OutboxStatus.FAILED
            outcome = "failed"
        else:
            event.next_attempt_at = now + backoff(event.attempts)
            outcome = "retried"
        db.commit()
        return outcome


def process_batch(
    session_factory: Callable[[], Session], *, limit: int = 50, now: datetime | None = None
) -> BatchResult:
    result = BatchResult()
    for _ in range(limit):
        current = now or utcnow()
        with session_factory() as db:
            event = _claim(db, current)
            if event is None:
                break
            event_id, name = event.id, event.name
            try:
                rules = handle_event(db, event)
                event.attempts += 1
                event.status = OutboxStatus.DONE
                event.processed_at = current
                db.commit()
                result.processed += 1
                log.info(
                    "event processed",
                    extra={"event_id": str(event_id), "event": name, "rules": rules},
                )
                continue
            except Exception as exc:  # any handler failure: undo its writes, then record
                db.rollback()
                error = f"{type(exc).__name__}: {exc}"
        outcome = _record_failure(session_factory, event_id, error, current)
        if outcome == "failed":
            result.failed += 1
        elif outcome == "retried":
            result.retried += 1
        result.errors.append(f"{name}: {error}")
        log.warning(
            "event failed", extra={"event_id": str(event_id), "event": name, "outcome": outcome}
        )
    return result
