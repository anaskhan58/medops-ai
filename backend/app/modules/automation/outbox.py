"""Write automation-relevant domain events to the transactional outbox."""

from sqlalchemy.orm import Session

from app.core.events import WILDCARD, DomainEvent, EventBus
from app.modules.automation.models import OutboxEvent
from app.modules.automation.rules import automation_event_names


def enqueue(db: Session, event: DomainEvent) -> None:
    """Runs inside the publisher's transaction (event bus handlers are synchronous).

    So the outbox row commits or rolls back together with the business change that
    produced it: no "event without change" and no "change without event".
    """
    if event.name not in automation_event_names():
        return
    db.add(
        OutboxEvent(
            name=event.name,
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            actor_id=event.actor_id,
            payload=event.payload,
            occurred_at=event.occurred_at,
            next_attempt_at=event.occurred_at,
        )
    )


def register(bus: EventBus) -> None:
    bus.subscribe(WILDCARD, enqueue)
