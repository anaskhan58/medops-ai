# Roadmap — 7-day MVP sprint

Principle: **thin vertical slices, each verified**. Every milestone ends with green tests,
updated docs/learning files and a commit.

## Smallest working end-to-end architecture
```
Next.js dashboard ──HTTP/JSON + JWT──▶ FastAPI (modular monolith) ──SQLAlchemy──▶ PostgreSQL + pgvector
                                            │
                                            ├── event bus ──▶ audit log / workflow rules
                                            └── LLMProvider (mock | Ollama | hosted) ◀── agents (LangGraph)
```
M1 proves the API → service → DB → event slice. M2 swaps in PostgreSQL. M3 adds the UI, which
completes the first true end-to-end path. AI features (M4–M6) plug into the same services.

| # | Day | Milestone | Key deliverables | Exit criteria |
|---|---|---|---|---|
| 1 | 1 | **Backend foundation** ✅ | Auth/JWT/RBAC, patients, providers, appointments (conflict detection, FSM, availability), event bus + audit, LLM provider interface, seed data, 36 tests, CI file | `pytest` green, live HTTP smoke test |
| 2 | 2 | **Postgres + infra** ✅ | docker-compose (Postgres 17 + pgvector 0.8.7), Alembic (2 migrations), psycopg 3, exclusion constraints, concurrency tests + negative control, dashboard summary endpoint, CI Postgres job | 44 pass on SQLite, 48 pass on Postgres, 92% coverage. CI not yet run on GitHub (repo not pushed) |
| 3 | 3 | **Admin dashboard** ✅ | Next.js 16 + React 19 + TS + Tailwind 4: BFF login (httpOnly cookie), KPI dashboard, patient search/register, appointment filters + status changes, 3-step booking flow; generated API types; Vitest; CI frontend job | 24 Vitest tests, lint/types/build clean, browser walkthrough incl. stale-slot 409 and role checks (PROGRESS.md) |
| 4 | 4 | **RAG admin assistant** ✅ | 8 synthetic policy docs, structure-aware chunker, idempotent ingestion, pgvector `vector(768)` + HNSW, top-k + calibrated threshold, cited answers with citation verification, input + output guardrails, Assistant page, eval script | Eval: mock hit@1 0.82 / Ollama hit@1 0.95, hit@4 1.00; guardrails 19/19; backend 85 tests (PG), frontend 29 |
| 5 | 5 | **Multi-agent orchestration** ✅ | LangGraph 1.2 graph (guard → route → scheduling / analytics / knowledge / unsupported), rules-first NLU + Ollama JSON-schema fallback, booking *proposals* with confirm/reject (row-locked, atomic), metric-function analytics agent, RAG knowledge agent, `/agent` console page, agent eval script | Backend 158 tests on PostgreSQL incl. confirm race; frontend 33; eval: routing rules 24/27 (+LLM 25/27), extraction with LLM 6/6 per field; live Ollama walkthrough |
| 6 | 6 | **Docs intelligence + automation** ✅ | Transactional outbox + SKIP LOCKED worker (backoff, dead letter, admin retry), idempotent rules → tasks, rules-first document extraction + LLM fallback + grounding + injection tripwire, patient matching, validation-based indicator, human review, Documents/Tasks pages | PG 204 tests (92%) incl. 4-worker race; doc eval rules 41/59 → rules+LLM 55/59, 0 wrong-but-valid; frontend 40; browser walkthrough |
| 7 | 7 | **Hardening + presentation** ✅ | OpenAI-compatible provider, rate limits, security headers, JSON logs + request ids, live/ready probes, Docker Compose stack (db/migrate/api/worker/web), backup/restore drill, Playwright E2E, RELIABILITY + VERIFICATION_REPORT, interview pack | PG 218 tests (93%), Vitest 40, E2E 6/6 vs Docker, restore drill 12/12 tables; CI not run on GitHub |

## Deliberately out of scope (MVP)
Real EHR integration (FHIR/HL7), real PHI, clinical decision support, multi-tenant SaaS,
microservices, Kubernetes. Each is listed under *future work* in PROJECT_MASTERY.md.

## Known blockers / environment notes
- Docker Desktop must be running for the default database (`docker compose up -d db`). The
  container is published on host port **5433** so it never collides with the natively
  installed PostgreSQL 18 service (whose credentials we do not use).
- Redis is not installed. It will only be added if a milestone needs it (background job queue,
  rate limiting across instances); until then in-process / DB-backed alternatives are used.
