# MedOps AI

**Agentic healthcare operations platform** — scheduling, an administrative knowledge assistant,
a multi-agent operations agent, document intelligence and event-driven workflow automation
behind one admin console.

> ⚠️ **Synthetic data only.** MedOps AI automates *administrative operations*; it does **not**
> provide diagnosis or treatment recommendations. It is a portfolio project, verified locally;
> it has not been deployed, load-tested or assessed for regulatory compliance.

## Status: feature-complete (Milestones 1–7), feature freeze
See [docs/VERIFICATION_REPORT.md](docs/VERIFICATION_REPORT.md) for what was run and observed,
and [PROGRESS.md](PROGRESS.md) for the day-by-day log.

| Capability | Milestone |
|---|---|
| JWT auth + role-based access (admin / staff / clinician), audit log without patient data | M1 |
| Scheduling: conflict detection, clinic-hour rules, status state machine, availability | M1 |
| PostgreSQL 17 + pgvector, Alembic migrations, DB-level double-booking guard (exclusion constraints) | M2 |
| Next.js 16 admin console, backend-for-frontend auth (JWT in httpOnly cookie) | M3 |
| RAG admin assistant: pgvector HNSW, cited answers, clinical/emergency refusal, eval set | M4 |
| LangGraph operations agent: supervisor → scheduling / analytics / knowledge; human-confirmed bookings | M5 |
| Document intelligence: rules-first extraction + LLM fallback, grounding, injection tripwire, patient matching, human review | M6 |
| Transactional outbox + `SKIP LOCKED` worker → idempotent automation rules → task inbox | M6 |
| LLM providers: offline mock · local Ollama · any OpenAI-compatible endpoint | M1/M4/M7 |
| Rate limiting, security headers, JSON logs, liveness/readiness probes, Docker Compose stack, backup/restore drill, Playwright E2E | M7 |

## Quick start A — full local stack (Docker)
```powershell
copy .env.example .env     # set MEDOPS_JWT_SECRET: python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up -d --build
```
Console: http://localhost:3001 · API: http://127.0.0.1:8001 (`/health/ready`).
Demo accounts: `admin@example.com`, `staff@example.com`, `provider@example.com`; password =
`MEDOPS_SEED_PASSWORD` (`.env.example`). Default model provider is the offline mock; see
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for Ollama or an OpenAI-compatible endpoint.

## Quick start B — from source (development)
Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Docker Desktop, Node.js 24.
```powershell
docker compose up -d db                       # PostgreSQL 17 + pgvector on 127.0.0.1:5433
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.seed --reset             # synthetic users, patients, appointments, documents
uv run python scripts/ingest_knowledge.py     # index knowledge_base/*.md for the assistant
uv run uvicorn app.main:app --reload          # http://127.0.0.1:8000/docs
uv run python -m app.worker                   # (2nd terminal) automation worker
cd ..\frontend ; npm install ; npm run dev    # (3rd terminal) http://localhost:3000
```
Local models: install [Ollama](https://ollama.com), pull `llama3.2` and `nomic-embed-text`, set
`$env:MEDOPS_LLM_PROVIDER = "ollama"` for the ingest script and the API.

> Windows: if the repo sits under a very long path, compiled packages fail to load (MAX_PATH).
> Set `$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\medops-ai"` first.

## Tests and evaluations
```powershell
cd backend
uv run pytest                                                     # in-memory SQLite
$env:MEDOPS_TEST_DATABASE_URL = "postgresql+psycopg://medops:medops@127.0.0.1:5433/medops_test"
uv run pytest --cov=app                                           # PostgreSQL incl. concurrency
uv run python scripts/eval_documents.py [--provider ollama|openai]   # rules only vs rules + model
uv run python scripts/eval_rag.py --provider mock ; uv run python scripts/eval_agents.py
cd ..\frontend ; npm test ; npm run lint ; npm run typecheck
npm run e2e                                                       # Playwright, needs the Docker stack
```

## Documentation
- Engineering: [Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE_SCHEMA.md) ·
  [API](docs/API_REFERENCE.md) · [Tech stack](docs/TECH_STACK.md) ·
  [Design decisions](docs/DESIGN_DECISIONS.md) · [Security](docs/SECURITY.md) ·
  [Reliability](docs/RELIABILITY.md) · [Testing](docs/TESTING.md) ·
  [Deployment](docs/DEPLOYMENT.md) · [Verification report](docs/VERIFICATION_REPORT.md)
- Interview prep: start at [learning/README.md](learning/README.md) (maps every topic to a file).
