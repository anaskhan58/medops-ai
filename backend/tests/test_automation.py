"""Transactional outbox, worker, automation rules and tasks.

What these tests pin down:
- the outbox row commits/rolls back WITH the business change (no lost or phantom events)
- delivery is at-least-once (duplicates, redeliveries) but the business effect happens once
- a failing handler's partial writes are rolled back; retries back off; then status=failed
- concurrent workers never process the same event twice (PostgreSQL SKIP LOCKED)
"""

import threading
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.events import DomainEvent, event_bus
from app.core.types import utcnow
from app.modules.automation import rules, worker
from app.modules.automation.models import OutboxEvent, OutboxStatus, Task, TaskStatus
from app.modules.documents.models import Document, DocumentStatus, DocumentType
from app.modules.identity.models import Role
from tests.conftest import future_weekday_at, make_user, requires_postgres

API = "/api/v1"


def _outbox_count(db, name: str | None = None) -> int:
    stmt = select(func.count()).select_from(OutboxEvent)
    if name:
        stmt = stmt.where(OutboxEvent.name == name)
    return db.scalar(stmt)


def _task_count(db, key: str | None = None) -> int:
    stmt = select(func.count()).select_from(Task)
    if key:
        stmt = stmt.where(Task.idempotency_key == key)
    return db.scalar(stmt)


@pytest.fixture
def no_show(client, admin_headers, staff_headers):
    """A real appointment marked no-show through the API -> one outbox event."""
    provider = client.post(
        f"{API}/providers",
        headers=admin_headers,
        json={"full_name": "Dr. Out", "specialty": "Family Medicine", "department": "Primary"},
    ).json()["id"]
    patient = client.post(
        f"{API}/patients",
        headers=staff_headers,
        json={"first_name": "Nia", "last_name": "Box", "date_of_birth": "1985-02-03"},
    ).json()["id"]
    appt = client.post(
        f"{API}/appointments",
        headers=staff_headers,
        json={
            "patient_id": patient,
            "provider_id": provider,
            "start_at": future_weekday_at(9).isoformat(),
            "duration_minutes": 30,
        },
    ).json()["id"]
    resp = client.patch(
        f"{API}/appointments/{appt}/status", headers=staff_headers, json={"status": "no_show"}
    )
    assert resp.status_code == 200, resp.text
    return appt


def _documents(db, n: int) -> list[Document]:
    """n documents awaiting review, each with its own pending document.processed event."""
    user = make_user(db, f"up-{uuid.uuid4().hex[:6]}@test.example", Role.STAFF)
    docs = []
    for i in range(n):
        doc = Document(
            filename=f"doc{i}.txt",
            sha256=uuid.uuid4().hex + uuid.uuid4().hex,
            text="synthetic",
            doc_type=DocumentType.REFERRAL,
            classified_by="rules",
            fields={},
            match_method="none",
            candidate_patient_ids=[],
            confidence="low",
            confidence_reasons=[],
            uploaded_by_id=user.id,
        )
        db.add(doc)
        db.flush()
        event_bus.publish(db, DomainEvent("document.processed", "document", str(doc.id)))
        docs.append(doc)
    db.commit()
    return docs


# ------------------------------------------------------------------ outbox
def test_outbox_row_rolls_back_with_the_business_change(db):
    event_bus.publish(db, DomainEvent("appointment.no_show", "appointment", str(uuid.uuid4())))
    db.flush()
    assert _outbox_count(db) == 1  # visible inside the transaction...
    db.rollback()
    assert _outbox_count(db) == 0  # ...and gone with it: no phantom event


def test_only_automation_events_are_enqueued(db):
    event_bus.publish(db, DomainEvent("patient.created", "patient", str(uuid.uuid4())))
    db.commit()
    assert _outbox_count(db) == 0


def test_no_show_creates_one_follow_up_task(client, admin_headers, no_show, db):
    assert _outbox_count(db, "appointment.no_show") == 1
    run = client.post(f"{API}/automation/run", headers=admin_headers)
    assert run.status_code == 200 and run.json()["processed"] == 2, run.text  # booked + no-show
    task = db.scalar(select(Task).where(Task.idempotency_key == f"no_show_follow_up:{no_show}"))
    assert task is not None and task.kind == "no_show_follow_up"
    assert str(task.appointment_id) == no_show and task.status == TaskStatus.OPEN
    event = db.scalar(select(OutboxEvent).where(OutboxEvent.name == "appointment.no_show"))
    assert event.status == OutboxStatus.DONE and event.attempts == 1


def test_duplicate_events_and_redelivery_have_one_effect(db, no_show):
    # A second event for the same business fact (e.g. a duplicate publish)...
    event_bus.publish(db, DomainEvent("appointment.no_show", "appointment", no_show))
    db.commit()
    # appointment.booked + two appointment.no_show events
    assert worker.process_batch(SessionLocal).processed == 3
    # ...and a redelivery of an already-processed event (at-least-once).
    db.expire_all()  # the worker changed rows behind this session's back
    event = db.scalars(select(OutboxEvent).where(OutboxEvent.name == "appointment.no_show")).first()
    assert event.status == OutboxStatus.DONE
    event.status = OutboxStatus.PENDING
    db.commit()
    assert worker.process_batch(SessionLocal).processed == 1
    assert _task_count(db, f"no_show_follow_up:{no_show}") == 1


def test_rule_skips_when_state_changed_since_the_event(db):
    docs = _documents(db, 1)
    docs[0].status = DocumentStatus.APPROVED  # reviewed before the worker got to the event
    db.commit()
    assert worker.process_batch(SessionLocal).processed == 1
    assert _task_count(db) == 0


# ------------------------------------------------------- failure and retry
def test_failing_handler_rolls_back_and_backs_off(db, monkeypatch):
    _documents(db, 1)

    def half_done_then_crash(session, event):
        session.add(Task(kind="x", title="partial write", idempotency_key=f"partial:{event.id}"))
        session.flush()
        raise RuntimeError("downstream unavailable")

    monkeypatch.setattr(
        rules,
        "RULES",
        [rules.Rule("boom", frozenset({"document.processed"}), half_done_then_crash)],
    )
    now = utcnow()
    result = worker.process_batch(SessionLocal, now=now)
    assert (result.processed, result.retried, result.failed) == (0, 1, 0)
    assert "RuntimeError: downstream unavailable" in result.errors[0]
    assert _task_count(db) == 0  # the partial write was rolled back

    db.expire_all()
    event = db.scalars(select(OutboxEvent)).one()
    assert event.status == OutboxStatus.PENDING and event.attempts == 1
    assert event.next_attempt_at == now + timedelta(seconds=5)
    assert "downstream unavailable" in event.last_error

    # Not due yet -> not claimed.
    assert worker.process_batch(SessionLocal, now=now + timedelta(seconds=4)).retried == 0

    later = now
    for _ in range(worker.MAX_ATTEMPTS - 1):
        later += timedelta(minutes=10)
        worker.process_batch(SessionLocal, now=later)
    db.expire_all()
    event = db.scalars(select(OutboxEvent)).one()
    assert event.status == OutboxStatus.FAILED and event.attempts == worker.MAX_ATTEMPTS
    # Failed events are never picked up again automatically.
    assert worker.process_batch(SessionLocal, now=later + timedelta(days=1)).retried == 0


def test_admin_can_retry_a_failed_event(client, admin_headers, staff_headers, db):
    _documents(db, 1)
    event = db.scalars(select(OutboxEvent)).one()
    event.status, event.attempts, event.last_error = OutboxStatus.FAILED, 5, "boom"
    db.commit()

    url = f"{API}/automation/outbox/{event.id}/retry"
    assert client.post(url, headers=staff_headers).status_code == 403
    resp = client.post(url, headers=admin_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "pending" and resp.json()["attempts"] == 0
    assert client.post(url, headers=admin_headers).status_code == 422  # only failed events

    summary = client.get(f"{API}/automation/outbox", headers=admin_headers).json()
    assert summary["counts"]["pending"] == 1
    assert client.post(f"{API}/automation/run", headers=admin_headers).json()["processed"] == 1
    assert _task_count(db) == 1


def test_backoff_doubles_and_is_capped():
    assert [worker.backoff(n).total_seconds() for n in (1, 2, 3, 4)] == [5, 10, 20, 40]
    assert worker.backoff(20).total_seconds() == worker.MAX_BACKOFF_SECONDS


# ------------------------------------------------------------ concurrency
@requires_postgres
def test_concurrent_workers_never_process_an_event_twice(db):
    docs = _documents(db, 40)
    barrier = threading.Barrier(4)
    results: list[worker.BatchResult] = []

    def run():
        barrier.wait()
        results.append(worker.process_batch(SessionLocal, limit=100))

    threads = [threading.Thread(target=run) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sum(r.processed for r in results) == 40
    assert all(not r.errors for r in results)
    events = db.scalars(select(OutboxEvent)).all()
    assert all(e.status == OutboxStatus.DONE and e.attempts == 1 for e in events)
    assert _task_count(db) == len(docs)


@requires_postgres
def test_unique_key_is_the_backstop_when_duplicates_race(db, monkeypatch):
    """Two workers handle two duplicate events at the same moment: the application-level
    'already exists?' check passes in both, the UNIQUE constraint rejects one insert."""
    doc = _documents(db, 1)[0]
    event_bus.publish(db, DomainEvent("document.processed", "document", str(doc.id)))
    db.commit()

    barrier = threading.Barrier(2)
    original = rules.create_task_once

    def racing(session, key, event, **fields):
        """create_task_once with a barrier between the existence check and the insert."""
        exists = session.scalar(select(Task.id).where(Task.idempotency_key == key))
        barrier.wait(timeout=10)  # both workers have now passed the check
        if exists:
            return None
        session.add(Task(idempotency_key=key, source_event_id=str(event.id), **fields))
        session.flush()  # second insert waits for the first commit, then violates UNIQUE

    monkeypatch.setattr(rules, "create_task_once", racing)
    now = utcnow()
    results: list[worker.BatchResult] = []
    threads = [
        threading.Thread(
            target=lambda: results.append(worker.process_batch(SessionLocal, limit=1, now=now))
        )
        for _ in range(2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted((r.processed, r.retried) for r in results) == [(0, 1), (1, 0)]
    assert "IntegrityError" in next(r for r in results if r.retried).errors[0]
    monkeypatch.setattr(rules, "create_task_once", original)
    # The retry later finds the task already there and completes without a second one.
    assert worker.process_batch(SessionLocal, now=now + timedelta(minutes=1)).processed == 1
    assert _task_count(db) == 1


# ----------------------------------------------------------------- tasks API
def test_task_lifecycle_and_authorization(
    client, admin_headers, staff_headers, provider_headers, db
):
    _documents(db, 1)
    client.post(f"{API}/automation/run", headers=admin_headers)

    assert client.get(f"{API}/tasks").status_code == 401
    assert client.get(f"{API}/tasks", headers=provider_headers).status_code == 403
    assert client.post(f"{API}/automation/run", headers=staff_headers).status_code == 403
    assert client.get(f"{API}/automation/outbox", headers=staff_headers).status_code == 403

    tasks = client.get(f"{API}/tasks", headers=staff_headers).json()
    assert len(tasks) == 1 and tasks[0]["kind"] == "review_document"
    assert tasks[0]["priority"] == "high"  # low confidence indicator -> high priority
    url = f"{API}/tasks/{tasks[0]['id']}"

    mine = client.patch(url, headers=staff_headers, json={"assign_to_me": True}).json()
    assert mine["assignee_id"] is not None and mine["status"] == "open"
    done = client.patch(url, headers=staff_headers, json={"status": "done"}).json()
    assert done["status"] == "done" and done["completed_at"] is not None
    reopen = client.patch(url, headers=staff_headers, json={"status": "open"})
    assert reopen.status_code == 422
    assert client.get(f"{API}/tasks?status=open", headers=staff_headers).json() == []
    assert (
        client.patch(f"{API}/tasks/{uuid.uuid4()}", headers=staff_headers, json={}).status_code
        == 404
    )
