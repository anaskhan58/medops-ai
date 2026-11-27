"""FastAPI application factory: wires settings, routers, error handling, events."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

import app.models  # noqa: F401  (registers all tables on Base.metadata)
from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.deps import DbSession
from app.core.errors import DomainError
from app.core.events import event_bus
from app.modules.audit import handlers as audit_handlers
from app.modules.audit.router import router as audit_router
from app.modules.identity.router import auth_router, users_router
from app.modules.patients.router import router as patients_router
from app.modules.scheduling.router import appointments_router, providers_router

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if get_settings().auto_create_tables:
        # MVP convenience; Alembic migrations replace this in Milestone 2.
        Base.metadata.create_all(engine)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Agentic healthcare operations platform. Synthetic data only; "
        "no diagnosis or treatment functionality.",
        lifespan=lifespan,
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

    for router in (
        auth_router,
        users_router,
        patients_router,
        providers_router,
        appointments_router,
        audit_router,
    ):
        app.include_router(router, prefix=API_PREFIX)

    @app.get("/health", tags=["ops"])
    def health(db: DbSession) -> dict[str, str]:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": engine.dialect.name}

    return app


app = create_app()
