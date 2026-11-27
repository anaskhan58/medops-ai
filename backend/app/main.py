"""FastAPI application factory: wires settings, routers, error handling, events.

The app never creates or alters tables at runtime: the schema is owned by Alembic
migrations (`alembic upgrade head`), applied as a separate release step.
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

import app.models  # noqa: F401  (registers all tables on Base.metadata)
from app.core.config import get_settings
from app.core.database import engine
from app.core.deps import DbSession
from app.core.errors import DomainError
from app.core.events import event_bus
from app.modules.agents.router import router as agents_router
from app.modules.analytics.router import router as analytics_router
from app.modules.assistant.router import router as assistant_router
from app.modules.audit import handlers as audit_handlers
from app.modules.audit.router import router as audit_router
from app.modules.automation import outbox
from app.modules.automation.router import automation_router, tasks_router
from app.modules.documents.router import router as documents_router
from app.modules.identity.router import auth_router, users_router
from app.modules.knowledge.router import router as knowledge_router
from app.modules.patients.router import router as patients_router
from app.modules.scheduling.router import appointments_router, providers_router

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.5.0",
        description="Agentic healthcare operations platform. Synthetic data only; "
        "no diagnosis or treatment functionality.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DomainError)
    async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    audit_handlers.register(event_bus)
    outbox.register(event_bus)

    for router in (
        auth_router,
        users_router,
        patients_router,
        providers_router,
        appointments_router,
        analytics_router,
        knowledge_router,
        assistant_router,
        agents_router,
        documents_router,
        tasks_router,
        automation_router,
        audit_router,
    ):
        app.include_router(router, prefix=API_PREFIX)

    @app.get("/health", tags=["ops"])
    def health(db: DbSession) -> dict[str, str | None]:
        db.execute(text("SELECT 1"))
        try:
            revision = db.scalar(text("SELECT version_num FROM alembic_version"))
        except DBAPIError:  # table missing -> migrations never applied
            db.rollback()
            revision = None
        return {
            "status": "ok" if revision else "degraded: run `alembic upgrade head`",
            "database": engine.dialect.name,
            "schema_revision": revision,
        }

    return app


app = create_app()
