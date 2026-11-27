"""Import every ORM model so Base.metadata knows all tables (create_all, migrations)."""

from app.modules.agents.models import AgentProposal
from app.modules.audit.models import AuditLog
from app.modules.automation.models import OutboxEvent, Task
from app.modules.documents.models import Document
from app.modules.identity.models import User
from app.modules.knowledge.models import KnowledgeChunk, KnowledgeDocument
from app.modules.patients.models import Patient
from app.modules.scheduling.models import Appointment, Provider

__all__ = [
    "AgentProposal",
    "Appointment",
    "AuditLog",
    "Document",
    "KnowledgeChunk",
    "KnowledgeDocument",
    "OutboxEvent",
    "Patient",
    "Provider",
    "Task",
    "User",
]
