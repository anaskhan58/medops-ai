# Mistakes & debugging log

Real problems hit while building, with root cause and fix. Great STAR-format interview stories.

## M-001 `DLL load failed ... The filename or extension is too long` (Day 1)
- **Symptom:** `pytest` crashed importing SQLAlchemy's compiled `_collections_cy` module.
- **Root cause:** Windows MAX_PATH (260 chars). The project lives in a deeply nested folder, so
  `.venv\Lib\site-packages\sqlalchemy\util\_collections_cy.cp312-win_amd64.pyd` exceeded it.
  Pure-Python files loaded fine; native extensions did not. Deleting the venv also failed for
  the same reason (needed the `\\?\` long-path prefix with `rd`).
- **Fix:** keep the venv at a short path: `UV_PROJECT_ENVIRONMENT=$HOME\.venvs\medops-ai`.
  Better long-term fix: clone the repo to a short path (e.g. `C:\dev\medops-ai`) or enable
  Windows long paths.
- **Lesson:** read the *last* line of a traceback first; "DLL load failed" + "too long" is an
  OS limit, not a library bug. Don't hide it with `DISABLE_SQLALCHEMY_CEXT_RUNTIME` — other
  native packages (pydantic-core, bcrypt) would fail next.

## M-002 Synthetic emails rejected with 422 (Day 1)
- **Symptom:** creating a patient returned 422; tests `KeyError: 'id'`.
- **Root cause:** `email-validator` rejects special-use TLDs like `.test` (RFC 6761). The seed
  data used `@medops.test`, which would also have made demo accounts unable to log in
  (`LoginRequest.email` is `EmailStr`).
- **Fix:** use `example.com` (reserved for documentation, accepted by validators).
- **Lesson:** print `resp.json()` on unexpected status codes — the 422 body names the field.
  Verify assumptions about "safe" test domains.

## M-003 Wrong assumption in an embedding test (Day 1)
- **Symptom:** `cos(a, b) = 0.866`, expected > 0.99.
- **Root cause:** the test compared "appointment cancellation policy" with "policy *for*
  appointment cancellation" — an extra word changes a bag-of-words vector (3 vs 4 tokens →
  cos = 3/√12 ≈ 0.866, exactly what we got).
- **Fix:** test what the mock actually guarantees (same words any order → identical vector;
  disjoint words → low similarity) and document that it has no synonym understanding.
- **Lesson:** when a number is "wrong", compute what it *should* be from first principles — it
  matched the maths, so the test, not the code, was wrong.

## M-004 Bash heredoc failed in the Windows shell (Day 1)
- A multi-file `cat <<'EOF'` script failed with "unexpected EOF". Switched to writing files
  individually. Lesson: prefer simple, one-purpose commands in unfamiliar shells.

## M-005 `MissingSectionHeaderError` from Alembic (Day 2)
- **Symptom:** `alembic revision` crashed: file contains no section headers; the first line
  printed as `ï»¿# A generic...`.
- **Root cause:** I edited `alembic.ini` with PowerShell 5.1 `Set-Content -Encoding utf8`,
  which prepends a UTF-8 **BOM** (bytes EF BB BF). Alembic reads the ini with the locale
  codec (cp1252), so the BOM became `ï»¿` glued to the first line.
- **Fix:** stripped BOMs from all text files; write files with
  `New-Object System.Text.UTF8Encoding($false)` or an editor.
- **Lesson:** `ï»¿` at the start of a line = a BOM read as cp1252. Recognise the mojibake.

## M-006 `alembic revision --autogenerate` hung forever (Day 2)
- **Symptom:** no output, killed after 2 minutes. A direct psycopg test with
  `connect_timeout=5`: `127.0.0.1` connected in ~1 s, `localhost` in ~6 s.
- **Root cause:** on Windows `localhost` resolves to IPv6 `::1` first. Docker published the
  port on IPv4 `127.0.0.1` only, and the `::1` attempt stalled instead of being refused.
  psycopg's default is to wait **indefinitely** for a connection.
- **Fix:** URLs use `127.0.0.1`; every Postgres connection gets `connect_timeout=5`.
- **Lesson:** a hang is a missing timeout. Bisect by measuring each hypothesis with a timeout
  rather than waiting. "Works but slow" (6 s) was the clue that a fallback was happening.

## M-008 A helper script pointed at the dev database instead of the test database (Day 2)
- **Symptom:** when I moved my ad-hoc race script into `backend/scripts/`, its new guard
  ("only run against a DB ending in `_test`") refused to start: the engine was on `medops`.
- **Root cause:** settings and the SQLAlchemy engine are created **at import time**. The script
  imported `tests.test_concurrency`, which imports `app.core.database` *before*
  `tests.conftest` (the module that copies `MEDOPS_TEST_DATABASE_URL` into
  `MEDOPS_DATABASE_URL`) is imported. So the engine was built from the default dev URL.
  The earlier ad-hoc runs had therefore run `DROP SCHEMA public CASCADE` on the **dev**
  database. Impact: none — at that moment the dev DB held only empty tables (it was
  migrated and seeded afterwards), and the results were re-run on `medops_test` and matched
  exactly (1/15, 5/15, 1/15).
- **Fix:** the script sets `MEDOPS_DATABASE_URL` itself before any app import. The pytest
  guard now checks `engine.url.database` (what we're actually connected to), not the URL
  string we meant to configure. (pytest itself was safe: it imports `conftest.py` before test
  modules.)
- **Lessons:** (1) import-time side effects (global engine) make import order matter — a reason
  many codebases use an app factory / lazy engine; (2) destructive operations must verify the
  real target, not the intended one; (3) the guard paid for itself the first time it ran.

## M-007 (not a bug — a verification habit) Would the race test catch the bug? (Day 2)
- The concurrency tests passed first time, which proves nothing on its own. Dropping the
  patient constraint and re-running showed 5/5 bookings succeeding in 15/15 trials — so the
  test *does* detect the race, and the constraint is what fixes it.
- **Lesson:** for every safety mechanism, run a negative control at least once.
