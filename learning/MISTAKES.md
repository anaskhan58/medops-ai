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
