"""FastAPI application factory: wires settings, routers, error handling, events.

The app never creates or alters tables at runtime: the schema is owned by Alembic
migrations (`alembic upgrade head`), applied as a separate release step.
"""

from functools import lru_cache
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

import app.models  # noqa: F401  (registers all tables on Base.metadata)
from app.core import middleware
from app.core.config import get_settings
from app.core.database import engine
from app.core.deps import DbSession
from app.core.errors import DomainError
from app.core.events import event_bus
from app.core.logging import configure_logging
from app.core.ratelimit import RateLimitedError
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

API_PREFIX = middleware.API_PREFIX
BACKEND_DIR = Path(__file__).resolve().parents[1]


@lru_cache
def expected_revision() -> str | None:
    """The newest migration shipped with this code (readiness: is the DB migrated?)."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return ScriptDirectory.from_config(cfg).get_current_head()


def _db_revision(db) -> str | None:
    db.execute(text("SELECT 1"))
    try:
        return db.scalar(text("SELECT version_num FROM alembic_version"))
    except DBAPIError:  # table missing -> migrations never applied
        db.rollback()
        return None


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    production = settings.environment == "production"
    app = FastAPI(
        title=settings.app_name,
        version="0.7.0",
        description="Agentic healthcare operations platform. Synthetic data only; "
        "no diagnosis or treatment functionality.",
        # Interactive docs are a development convenience, not a production surface.
        docs_url=None if production else "/docs",
        redoc_url=None if production else "/redoc",
        openapi_url=None if production else "/openapi.json",
    )
    middleware.install(app, settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DomainError)
    async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        headers = (
            {"Retry-After": str(exc.retry_after)} if isinstance(exc, RateLimitedError) else None
        )
        return JSONResponse(
            status_code=exc.status_code, content={"detail": exc.message}, headers=headers
        )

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
        """Human-friendly summary (kept for compatibility; probes use /health/ready)."""
        revision = _db_revision(db)
        return {
            "status": "ok" if revision else "degraded: run `alembic upgrade head`",
            "database": engine.dialect.name,
            "schema_revision": revision,
        }

    @app.get("/health/live", tags=["ops"])
    def live() -> dict[str, str]:
        """Liveness: the process answers. Never touches the database, so a database outage
        doesn't make the orchestrator restart healthy API processes."""
        return {"status": "ok"}

    @app.get("/health/ready", tags=["ops"])
    def ready(db: DbSession, response: Response) -> dict[str, str | None]:
        """Readiness: database reachable AND migrated to the revision this code expects.
        The LLM is deliberately not checked: it is optional (rules-first fallbacks)."""
        expected = expected_revision()
        try:
            revision = _db_revision(db)
        except DBAPIError:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "database unavailable", "schema_revision": None, "expected": expected}
        ok = revision == expected
        if not ok:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "ok" if ok else "schema not at expected revision",
            "schema_revision": revision,
            "expected": expected,
        }

    return app


app = create_app()
