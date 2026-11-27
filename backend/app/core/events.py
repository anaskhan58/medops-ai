"""In-process domain event bus.

Services publish events (e.g. ``appointment.booked``); handlers react
(audit logging now, workflow automations later). Handlers run synchronously
inside the caller's DB transaction, so an event's side effects commit or
roll back together with the change that caused them.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.types import utcnow


@dataclass(frozen=True)
class DomainEvent:
    name: str
    entity_type: str
    entity_id: str
    actor_id: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    occurred_at: datetime = field(default_factory=utcnow)


Handler = Callable[[Session, DomainEvent], None]
WILDCARD = "*"


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: Handler) -> None:
        if handler not in self._handlers[event_name]:
            self._handlers[event_name].append(handler)

    def publish(self, db: Session, event: DomainEvent) -> None:
        for handler in [*self._handlers[event.name], *self._handlers[WILDCARD]]:
            handler(db, event)

    def clear(self) -> None:
        self._handlers.clear()


event_bus = EventBus()
