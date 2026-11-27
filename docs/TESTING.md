# Testing

## How to run (in `backend/`)
```powershell
uv run pytest                     # in-memory SQLite: fast, no Docker; Postgres-only tests skip
uv run pytest -k booking -x -vv   # subset, stop at first failure, verbose

# Full suite on PostgreSQL (needs `docker compose up -d db`):
$env:MEDOPS_TEST_DATABASE_URL = "postgresql+psycopg://medops:medops@127.0.0.1:5433/medops_test"
uv run pytest --cov=app --cov-report=term-missing
```

## Latest results (2026-11-27, Milestone 7) - see docs/VERIFICATION_REPORT.md
| Run | Result |
|---|---|
| Backend, SQLite | `211 passed, 7 skipped` (PostgreSQL-only tests skipped) |
| Backend, PostgreSQL 17 | `218 passed`, coverage **93%** (3266 statements, 235 missed) |
| Frontend (Vitest) | `40 passed`; lint, typecheck, production build clean |
| E2E (Playwright 1.65.1, Chromium) | `6 passed` against the Docker Compose stack |
| Lint | ruff check + format: clean |
| GitHub Actions | **green** - 3 jobs: SQLite 1m19s, frontend 47s, PostgreSQL 1m30s ([run 46047964684](https://github.com/anaskhan58/medops-ai/actions/runs/46047964684)); first run failed the API-contract check, fixed in `891e9a9` |

Lowest-coverage files and why: `app/llm/ollama.py` 39% (needs a live Ollama — will get an
opt-in integration test in M4); `app/seed.py` 76% (the CLI `main()` isn't exercised;
`seed()` is); `core/database.py` SQLite/Postgres branches — each run covers one.

## Strategy
| Level | What | Files |
|---|---|---|
| Unit | event bus, UTC column type, mock LLM, provider factory, settings guard | `test_core.py` |
| API / integration | real app + real SQLAlchemy + real DB through HTTP | `test_auth.py`, `test_patients.py`, `test_scheduling.py`, `test_analytics.py` |
| Migrations | head revision, model↔migration drift, downgrade→upgrade, Postgres extensions/constraints | `test_migrations.py` |
| Concurrency (Postgres) | 5 threads racing via a `threading.Barrier`; exactly one booking may win; constraint blocks bypassing writes | `test_concurrency.py` |
| Data | seed generator obeys the same invariants as the constraints | `test_seed.py` |
| Smoke (manual) | live uvicorn + seeded Postgres + httpx script | recorded in PROGRESS.md |

## Isolation
`tests/conftest.py` sets `MEDOPS_DATABASE_URL` from `MEDOPS_TEST_DATABASE_URL` (default
`sqlite://`) **before** importing the app (settings/engine are created at import).
- Session start: on Postgres, `DROP SCHEMA public CASCADE` (only if the DB name ends in
  `_test`), then **`alembic upgrade head`** — the schema under test is built by the real
  migrations, on the test engine's own connection (required for in-memory SQLite).
- After each test: `TRUNCATE ... CASCADE` (Postgres) or `DELETE` children-first (SQLite).
  Faster than rebuilding the schema per test, and the schema itself is never touched.

## Proving the concurrency tests can fail (negative control)
A test that passes is only meaningful if it would fail without the fix. Reproduce with
`uv run python scripts/race_negative_control.py` (PostgreSQL `medops_test` only; refuses any
other DB). 15 trials × 5 concurrent bookings each:

| Scenario | Bookings that succeeded |
|---|---|
| Same patient, 5 providers, constraint present | 1 in 15/15 trials |
| Same patient, 5 providers, **patient constraint dropped** | **5 in 15/15 trials** |
| Same provider, 5 patients, provider constraint dropped (row lock only) | 1 in 15/15 trials |

## RAG assistant (M4)
| What | Where |
|---|---|
| Chunking (sections, splitting, determinism, real KB bounds) | `tests/test_knowledge.py` |
| Ingestion: idempotent, update/remove sync, model change re-embeds, dimension guard | `tests/test_knowledge.py` |
| Vector search ranking + embedding-space filter (SQLite scan and pgvector `<=>`) | `tests/test_knowledge.py` (runs on both DBs) |
| Guardrails (eval set + output guard), prompt shape, citation stripping | `tests/test_assistant.py` |
| Pipeline: grounded answer, refusals with **zero model calls**, no-answer paths, output blocking, ungrounded flag, 503 on outages, audit without text, auth | `tests/test_assistant.py` (SpyLLM overrides `get_llm`) |
| Quality floor for the deterministic mock: hit@1 ≥ 0.80, hit@4 ≥ 0.90, MRR ≥ 0.85 | `tests/test_assistant.py` |
| Full report incl. Ollama | `uv run python scripts/eval_rag.py --provider ollama --answers` |

Latest eval (2026-11-27; 22 answerable / 6 out-of-scope / 19 guardrail questions):

| Provider | hit@1 | hit@4 | MRR | guardrails |
|---|---|---|---|---|
| mock (lexical) | 0.82 | 0.91 | 0.86 | 19/19 |
| Ollama nomic-embed-text | 0.95 | 1.00 | 0.98 | 19/19 |

Limits of this eval: small, single-author synthetic set; **document-level** hits (a correct
document with the wrong passage still counts — observed with the mock); no faithfulness or
answer-correctness scoring; Ollama numbers come from one machine and aren't run in CI.

## Operations agent (M5)
| What | Where |
|---|---|
| Date/time/duration/visit-type parsing with a fixed "today"; references; rule router | `tests/test_agent_nlp.py` |
| Availability, proposal → confirm/reject, ownership, expiry, slot taken before confirm, ambiguous patient, missing time, busy time, typo/specialty clinicians, weekend, role limits | `tests/test_agents.py` |
| Each analytics metric + capability fallback; knowledge routing with sources; guardrail with 0 model calls | `tests/test_agents.py` |
| LLM fallback: routes only when rules unsure, fills only missing fields, invalid JSON ignored (`StructuredFake`) | `tests/test_agents.py` |
| Simultaneous confirms book exactly once (PostgreSQL threads) | `tests/test_agents.py` |
| Rule-router accuracy floor ≥ 0.80 on `evals/agent_eval.json` | `tests/test_agents.py` |
| AgentReply component (options, trace, injected proposal UI, tables) | `frontend/src/components/agent.test.tsx` |
| Full rules-vs-LLM report | `uv run python scripts/eval_agents.py [--provider ollama]` |

Latest agent eval (2026-11-27): routing rules 24/27, with llama3.2 fallback 25/27; extraction
with fallback 6/6 for patient, clinician, date, time (rules alone 3/6, 4/6, 6/6, 6/6). LLM
results vary between runs and prompts (see PROGRESS.md Day 5).

## Frontend (M3)
```powershell
cd frontend
npm test            # Vitest: 24 tests, 2 files
npm run lint ; npm run typecheck ; npm run build
```
| Level | What | Files |
|---|---|---|
| Unit | UTC formatting, rounding, hours, dates/weekends, URL builder, page parsing, **open-redirect guard**, FastAPI error flattening, `nullIfMissing`, role helpers | `src/lib/lib.test.ts` |
| Component | StatusBadge, KpiCard, UpcomingBars (scaling, all-zero), UtilizationList ordering, Pagination (links keep filters, edges), nav active link | `src/components/components.test.tsx` |
| Build | Cache Components prerender rules (fails on runtime data outside Suspense) | `npm run build` |
| Contract | regenerated OpenAPI + TS types must match committed files | CI `frontend` job |
| Manual browser walkthrough | login/redirects, dashboard numbers, search, booking, **stale-slot 409 + refresh**, cancel, role-based UI, httpOnly cookie | PROGRESS.md Day 3 |

Async Server Components can't be rendered by Vitest, so page-level behaviour is covered by
browser walkthroughs and the Playwright E2E suite (M7).

## Documents and automation (M6) - `test_documents.py`, `test_automation.py`
- Unit: normalisers (dates incl. ambiguous `12/04/1988`, MRN, urgency incl. "not urgent",
  specialty aliases, phone, email), classifier ties, grounding, injection tripwire.
- Pipeline through the API: match methods (`mrn+dob`, `conflict`, `name+dob`, never name-only),
  indicator levels, LLM fallback with a fake structured provider, duplicates (409).
- Review: approve applies a contact update atomically; a crash after the patient update rolls
  everything back; reviewer input re-validated; reject; permissions.
- Outbox: row rolls back with the change; only automation events enqueued; duplicate events
  and redelivery → one task; handler failure → rollback, backoff, `failed`, admin retry.
- PostgreSQL concurrency: 4 workers × 40 events → each processed exactly once
  (`attempts = 1`); two workers racing duplicates → UNIQUE backstop → one task.
- Eval floor: the synthetic document set with rules only must keep labelled fields 100 % and
  zero wrong-but-valid values.

## Hardening (M7) - `test_hardening.py`
Security headers, request-id echo/replacement, access log records route templates (a search
term must not appear), liveness/readiness (incl. schema behind → 503), login and AI rate
limits (429 + `Retry-After`), sliding-window unit test with a fake clock, production settings
(secret strength, docs hidden, HTTPS for remote model servers), OpenAI-compatible provider via
`httpx.MockTransport` (request shape, auth header, embeddings order, key never in errors).

## End-to-end (M7) - `frontend/e2e/console.spec.ts`
Runs against a running stack (`docker compose up -d --build`, then `npm run e2e` in
`frontend/`): sign-in redirect round trip; upload → review → approve by MRN → worker creates
the booking task; prompt-injection sample flagged with 0 model calls; clinician blocked from
operations pages; console + API security headers and production `/docs` 404; login rate limit.
Gotcha found: Next 16 keeps visited routes mounted but hidden, so text locators must filter
`{ visible: true }`.

## Not covered yet (honest list)
- Load/performance (no benchmarks run, none claimed); worker throughput.
- Live model calls are not in the automated suite (evals are run by hand; results in PROGRESS.md).
- E2E is not in CI; it was run locally against Docker only.
- Clock-sensitive edge: `test_today_counts` assumes the test doesn't straddle UTC midnight.
