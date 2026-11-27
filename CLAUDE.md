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
- `frontend/` Next.js 16 admin console (BFF: talks to FastAPI server-side only).
- `docs/` engineering docs. `learning/` interview-prep material — update both with every feature.

## Conventions
- Routers stay thin: parse/validate → call service → serialise. Business rules live in services.
- Services raise `app.core.errors.DomainError` subclasses; never `HTTPException`.
- Every state change publishes a `DomainEvent` via `event_bus` before `db.commit()`.
- Datetimes are timezone-aware UTC everywhere (`UTCDateTime` column type rejects naive values).
- No PHI values in audit logs or application logs — field names / ids only.

## AI / RAG rules
- Guardrails run **before** retrieval or any model call; never send refused questions to a model.
- Retrieval always filters by the current `embedding_model_id`; never compare vectors from
  different embedding models. Switching provider ⇒ run `scripts/ingest_knowledge.py`.
- Never log or audit question/answer text (may contain patient details).
- Similarity thresholds are per provider and calibrated with `scripts/eval_rag.py`; re-run the
  eval and update `DEFAULT_MIN_SCORE` (with the numbers) when documents or models change.
- Report eval numbers exactly as printed; never round up or extrapolate.
- Tests use the mock provider (override `get_llm`); Ollama is for manual eval only.

## Agent rules (`app/modules/agents/`)
- Agents never write business data directly. Side effects go through a proposal that a human
  confirms; confirmation calls the normal service (`book_appointment(commit=False)`).
- Rules first; call the LLM only for what rules couldn't determine, and only via
  `ask_structured` (JSON schema + Pydantic validation). The LLM extracts raw phrases; code
  parses dates/times and resolves patients/clinicians.
- Structured-output models must use **required-but-nullable** fields (no `= None` defaults):
  optional keys get silently dropped by the model (MISTAKES.md M-019).
- Analytics answers only via the fixed functions in `modules/analytics/service.py`.
- Never put free text from staff messages into audit payloads.
- Re-run `scripts/eval_agents.py` (and with `--provider ollama`) after changing rules or prompts;
  never copy eval messages into prompts as few-shot examples.

## Frontend rules (`frontend/`)
- Read `frontend/AGENTS.md` and the bundled docs in `node_modules/next/dist/docs/` before
  using a Next.js API: v16 differs from older tutorials.
- Only `src/lib/api/client.ts` (`apiFetch`) talks to FastAPI, and only on the server. Never
  expose the JWT or API URL to the browser; never use `NEXT_PUBLIC_` for them.
- Mutations = Server Actions in `src/app/actions/`; they catch `ApiError` and return
  `{error}`; `redirect()` stays outside try/catch.
- Anything reading cookies, `searchParams`, the clock or the API goes inside `<Suspense>`;
  call `await connection()` before `new Date()`. Never add `"use cache"` to patient data.
- API types come from `npm run gen:api` (after `backend/scripts/export_openapi.py`) — never
  hand-write API shapes.
- When editing, add imports before usages (dev hot-reload compiles in between).

## Database rules
- Schema changes = new Alembic migration (`uv run alembic revision --autogenerate -m "..."`),
  then review it by hand. The app never calls `create_all`.
- `tests/test_migrations.py` fails if models and migrations drift.
- Use `127.0.0.1`, never `localhost`, in DB URLs (IPv6 stall on Windows — MISTAKES.md M-006).
- PostgreSQL-only DDL goes behind `if op.get_bind().dialect.name == "postgresql"`.

## Commands
This checkout lives under a very long Windows path, so the virtualenv is kept outside the repo:
```powershell
docker compose up -d db                                  # repo root
cd backend
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\medops-ai"   # not needed once the repo is at a short path
uv sync
uv run alembic upgrade head
uv run python -m app.seed --reset
uv run uvicorn app.main:app --reload
uv run pytest                                            # SQLite
$env:MEDOPS_TEST_DATABASE_URL = "postgresql+psycopg://medops:medops@127.0.0.1:5433/medops_test"
uv run pytest --cov=app                                  # PostgreSQL (full suite)
uv run ruff check . ; uv run ruff format .
```
PowerShell 5.1: never write config files with `Set-Content -Encoding utf8` (adds a BOM).

## Definition of done for a milestone
Tests pass locally on SQLite **and** PostgreSQL, frontend `npm test`/lint/typecheck/build
clean, UI changes checked in a real browser (output pasted in PROGRESS.md), ruff clean,
docs + learning files updated, one meaningful commit.
