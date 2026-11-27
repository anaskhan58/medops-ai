# Testing

## How to run (in `backend/`)
```powershell
uv run pytest                     # in-memory SQLite: fast, no Docker; Postgres-only tests skip
uv run pytest -k booking -x -vv   # subset, stop at first failure, verbose

# Full suite on PostgreSQL (needs `docker compose up -d db`):
$env:MEDOPS_TEST_DATABASE_URL = "postgresql+psycopg://medops:medops@127.0.0.1:5433/medops_test"
uv run pytest --cov=app --cov-report=term-missing
```

## Latest results (2026-11-27, Milestone 2)
| Run | Result |
|---|---|
| SQLite | `44 passed, 4 skipped` |
| PostgreSQL 17.12 | `48 passed`, coverage **92%** (981 statements, 74 missed) |
| Lint | ruff check + format: clean |
| GitHub Actions | **not run yet** (repo not pushed) |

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

## Not covered yet (honest list)
- Live Ollama calls; frontend; load/performance (no benchmarks run, none claimed).
- Clock-sensitive edge: `test_today_counts` assumes the test doesn't straddle UTC midnight.
