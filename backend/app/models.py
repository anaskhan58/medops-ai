"""Import every ORM model so Base.metadata knows all tables (create_all, migrations)."""

from app.modules.audit.models import AuditLog
from app.modules.identity.models import User
from app.modules.knowledge.models import KnowledgeChunk, KnowledgeDocument
from app.modules.patients.models import Patient
from app.modules.scheduling.models import Appointment, Provider

__all__ = [
    "Appointment",
    "AuditLog",
    "KnowledgeChunk",
    "KnowledgeDocument",
    "Patient",
    "Provider",
    "User",
]
