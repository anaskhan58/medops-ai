# CLAUDE.md — working agreement for AI assistants on MedOps AI

## What this is
MedOps AI: agentic healthcare **operations** platform (scheduling, admin RAG, document
intelligence, workflow automation, NL analytics, admin dashboard). Portfolio project for
SDE / AI-engineering interviews.

## Hard rules
- **Synthetic data only.** Never add real patient data or anything resembling it.
- **No diagnosis or treatment features.** Agents answer administrative questions only and must
  refuse clinical advice.
- **Never fabricate** test results, benchmarks, production readiness or business outcomes in
  docs. PROGRESS.md records only what was run and observed.
- Do not add `Co-Authored-By: Claude` or other AI attribution to commits.
- Ask before: destructive ops, paid services, external deployments, major architecture changes,
  anything touching real credentials.

## Layout
- `backend/` FastAPI modular monolith. `app/core` = cross-cutting (config, db, security, events,
  deps). `app/modules/<domain>/{models,schemas,service,router}.py`. `app/llm` = provider strategy.
- `frontend/` Next.js dashboard (Milestone 3, not yet created).
- `docs/` engineering docs. `learning/` interview-prep material — update both with every feature.

## Conventions
- Routers stay thin: parse/validate → call service → serialise. Business rules live in services.
- Services raise `app.core.errors.DomainError` subclasses; never `HTTPException`.
- Every state change publishes a `DomainEvent` via `event_bus` before `db.commit()`.
- Datetimes are timezone-aware UTC everywhere (`UTCDateTime` column type rejects naive values).
- No PHI values in audit logs or application logs — field names / ids only.

## Commands (run in `backend/`)
This checkout lives under a very long Windows path, so the virtualenv is kept outside the repo:
```powershell
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\medops-ai"   # not needed once the repo is at a short path
uv sync
uv run pytest
uv run ruff check . ; uv run ruff format .
uv run python -m app.seed --reset
uv run uvicorn app.main:app --reload
```

## Definition of done for a milestone
Tests pass locally (output pasted in PROGRESS.md), ruff clean, docs + learning files updated,
one meaningful commit.
