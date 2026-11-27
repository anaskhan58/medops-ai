# MedOps AI

**Agentic healthcare operations platform** — scheduling, administrative knowledge assistant,
document intelligence, workflow automation and natural-language analytics behind one admin
dashboard.

> ⚠️ Uses **synthetic data only**. MedOps AI automates *administrative operations*; it does **not**
> provide diagnosis or treatment recommendations.

## Status
Milestone 1 of 7 complete — backend foundation. See [ROADMAP.md](ROADMAP.md) and
[PROGRESS.md](PROGRESS.md) for what is verified.

| Capability | Status |
|---|---|
| JWT auth + role-based access (admin / staff / provider) | ✅ M1 |
| Patients (synthetic) CRUD + search + pagination | ✅ M1 |
| Scheduling: conflict detection, clinic-hour rules, status state machine, availability | ✅ M1 |
| Domain event bus + audit log | ✅ M1 |
| Pluggable LLM providers (mock / Ollama) | ✅ M1 (interface only; no agent uses it yet) |
| PostgreSQL + pgvector, Alembic, Docker Compose | ⏳ M2 |
| Next.js admin dashboard | ⏳ M3 |
| RAG administrative assistant | ⏳ M4 |
| LangGraph multi-agent orchestration | ⏳ M5 |
| Document intelligence + workflow automation | ⏳ M6 |

## Quick start (backend)
Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/).

```powershell
cd backend
uv sync
uv run python -m app.seed --reset      # synthetic users, providers, patients, appointments
uv run uvicorn app.main:app --reload   # http://localhost:8000/docs
```
Demo accounts and their password are listed in `backend/.env.example`.

Run tests: `uv run pytest`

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
