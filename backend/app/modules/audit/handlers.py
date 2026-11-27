from sqlalchemy.orm import Session

from app.core.events import WILDCARD, DomainEvent, EventBus
from app.modules.audit.models import AuditLog


def write_audit_log(db: Session, event: DomainEvent) -> None:
    db.add(
        AuditLog(
            actor_id=event.actor_id,
            action=event.name,
            entity_type=event.entity_type,
            entity_id=event.entity_id,
            detail=event.payload,
            created_at=event.occurred_at,
        )
    )


def register(bus: EventBus) -> None:
    bus.subscribe(WILDCARD, write_audit_log)
