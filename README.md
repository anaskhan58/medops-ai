# MedOps AI

**Agentic healthcare operations platform** — scheduling, administrative knowledge assistant,
document intelligence, workflow automation and natural-language analytics behind one admin
dashboard.

> ⚠️ Uses **synthetic data only**. MedOps AI automates *administrative operations*; it does **not**
> provide diagnosis or treatment recommendations.

## Status
Milestones 1–5 of 7 complete — backend on PostgreSQL, admin console, RAG admin assistant and a
LangGraph multi-agent operations agent with human-confirmed bookings. See
[ROADMAP.md](ROADMAP.md) and [PROGRESS.md](PROGRESS.md) for what is verified.

| Capability | Status |
|---|---|
| JWT auth + role-based access (admin / staff / provider) | ✅ M1 |
| Patients (synthetic) CRUD + search + pagination | ✅ M1 |
| Scheduling: conflict detection, clinic-hour rules, status state machine, availability | ✅ M1 |
| Domain event bus + audit log | ✅ M1 |
| Pluggable LLM providers (mock / Ollama) | ✅ M1 (interface only; no agent uses it yet) |
| PostgreSQL 17 + pgvector via Docker Compose, Alembic migrations | ✅ M2 |
| DB-level double-booking guard (exclusion constraints), race-condition tests | ✅ M2 |
| Dashboard summary API (counts, no-show / cancellation rates, utilization) | ✅ M2 |
| CI: SQLite job + PostgreSQL service-container job | ✅ M2 (file written; not yet run on GitHub) |
| Next.js admin console: login, dashboard, patients, appointments, booking flow | ✅ M3 |
| Backend-for-frontend auth (JWT in httpOnly cookie, never exposed to browser JS) | ✅ M3 |
| Generated TypeScript API types + CI contract-drift check | ✅ M3 |
| RAG admin assistant: pgvector + HNSW, cited answers, clinical/emergency refusal, eval set | ✅ M4 |
| Local LLMs via Ollama (`llama3.2`, `nomic-embed-text`) or offline mock | ✅ M4 |
| LangGraph multi-agent orchestration: supervisor → scheduling / analytics / knowledge agents | ✅ M5 |
| Human-in-the-loop bookings (agent proposals, confirm/reject, atomic + locked) | ✅ M5 |
| Rules-first language understanding with schema-constrained LLM fallback | ✅ M5 |
| Document intelligence + workflow automation | ⏳ M6 |

## Quick start
Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Docker Desktop, Node.js 24.

```powershell
docker compose up -d db                # PostgreSQL 17 + pgvector on 127.0.0.1:5433
cd backend
uv sync
uv run alembic upgrade head            # create / update the schema
uv run python -m app.seed --reset      # synthetic users, providers, patients, appointments
uv run python scripts/ingest_knowledge.py   # index knowledge_base/*.md for the assistant
uv run uvicorn app.main:app --reload   # API: http://127.0.0.1:8000/docs
```
The assistant uses the offline **mock** provider by default (instant, lexical, no model). For
real answers with local models: install [Ollama](https://ollama.com), `ollama pull llama3.2`
and `ollama pull nomic-embed-text`, then set `$env:MEDOPS_LLM_PROVIDER = "ollama"` for **both**
`scripts/ingest_knowledge.py` (re-embeds everything) and the API. Generated answers took
7–33 s each on the development laptop.
In a second terminal:
```powershell
cd frontend
npm install
npm run dev                            # console: http://localhost:3000
```
Demo accounts and their password are listed in `backend/.env.example`.
No Docker? Set `MEDOPS_DATABASE_URL=sqlite:///./medops.db` and run the same commands
(exclusion constraints are PostgreSQL-only).

Tests:
```powershell
uv run pytest                                   # fast, in-memory SQLite
$env:MEDOPS_TEST_DATABASE_URL = "postgresql+psycopg://medops:medops@127.0.0.1:5433/medops_test"
uv run pytest --cov=app                         # full suite incl. concurrency tests
cd ..\frontend ; npm test ; npm run lint ; npm run typecheck ; npm run build
```
Assistant quality report: `uv run python scripts/eval_rag.py --provider mock` (or `ollama --answers`).
Agent router/extraction report: `uv run python scripts/eval_agents.py` (or `--provider ollama`).

> Windows note: if the repo sits under a very long path, compiled packages fail to load
> (MAX_PATH). Set `$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\medops-ai"` first. See
> [learning/MISTAKES.md](learning/MISTAKES.md).

## Documentation
- Engineering: [Architecture](docs/ARCHITECTURE.md) · [Database](docs/DATABASE_SCHEMA.md) ·
  [API](docs/API_REFERENCE.md) · [Tech stack](docs/TECH_STACK.md) ·
  [Design decisions](docs/DESIGN_DECISIONS.md) · [Security](docs/SECURITY.md) ·
  [Testing](docs/TESTING.md) · [Deployment](docs/DEPLOYMENT.md)
- Interview prep: [Foundations](learning/FOUNDATIONS.md) ·
  [Code walkthrough](learning/CODE_WALKTHROUGH.md) · [Interview questions](learning/INTERVIEW_QUESTIONS.md) ·
  [Counter-questions](learning/COUNTER_QUESTIONS.md) · [Project mastery](learning/PROJECT_MASTERY.md) ·
  [30-min presentation](learning/30_MINUTE_PRESENTATION.md) · [Revision](learning/REVISION.md) ·
  [Mistakes log](learning/MISTAKES.md)
