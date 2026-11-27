# Testing

## How to run
```powershell
cd backend
uv run pytest            # all tests
uv run pytest -k booking # subset
uv run pytest -x -vv     # stop at first failure, verbose
```

## Strategy
| Level | What | Files |
|---|---|---|
| Unit | event bus, UTC column type, mock LLM, provider factory, settings guard | `tests/test_core.py` |
| API / integration | real FastAPI app + real SQLAlchemy + in-memory SQLite, through HTTP | `test_auth.py`, `test_patients.py`, `test_scheduling.py` |
| Smoke (manual, M1) | live uvicorn + seeded DB + httpx script | recorded in PROGRESS.md |

## Isolation
`tests/conftest.py` sets `MEDOPS_DATABASE_URL=sqlite://` **before** importing the app (settings
and engine are created at import). `StaticPool` keeps one shared in-memory connection. An
autouse fixture runs `create_all` before and `drop_all` after **each test** → no state leaks.

## What the M1 suite covers (36 tests, last run: 36 passed)
- Auth: login, `/me`, unknown-email vs wrong-password identical response, missing token,
  tampered token, expired token, `alg=none` forgery, RBAC 403s, duplicate email 409, email
  normalisation, password length.
- Patients: create/get/patch, partial update preserves fields, search + pagination, 404,
  future DOB 422, provider read-only, audit stores field names not values.
- Scheduling: booking, provider overlap 409, patient overlap 409, back-to-back allowed,
  past/before-open/after-close/weekend/naive datetime 422 (parametrised), cancel frees slot,
  terminal state locked, provider role can't book, availability excludes booked slots,
  list filters + ordering, audit event on booking.

## Not covered yet (honest list)
- Concurrency (two simultaneous bookings) — needs Postgres; planned M2 test with two
  connections/threads.
- Postgres-specific behaviour (row locks, exclusion constraint).
- Load/performance — no benchmarks have been run; none are claimed.
- Coverage % not measured yet (add `pytest-cov` in M2).
