# Practical exercises — change the code, prove it with a test

Interviewers often say "how would you add X?" Doing these once makes the answer concrete.
Each has: goal, where to change, how to prove it, and the trap. Do them on a branch; run
`uv run pytest` (SQLite) and, for anything with locks or constraints, the PostgreSQL suite.

## Warm-up (30-45 min each)
**E1. New automation rule: cancelled appointment → "offer the slot to the waitlist" task.**
- Change: `backend/app/modules/automation/rules.py` - a handler for `appointment.cancelled`
  with key `waitlist_offer:<appointment id>`; add it to `RULES`.
- Prove: test that cancelling via the API then `process_batch` creates exactly one task, and
  a duplicate event creates none (copy `test_duplicate_events_and_redelivery_have_one_effect`).
- Trap: forgetting that `automation_event_names()` controls what reaches the outbox - check
  the event really gets enqueued.

**E2. Add a field to insurance extraction: `plan_name`.**
- Change: `FIELDS_BY_TYPE`, `_LABELS`, `DocumentFields` (required-but-nullable!), the
  frontend `DOCUMENT_FIELDS`, the eval JSON; regenerate OpenAPI types if shapes change.
- Prove: unit test for the label, an eval case; re-run `scripts/eval_documents.py`.
- Trap: adding `plan_name: str | None = None` - optional keys get dropped by constrained
  decoding (MISTAKES.md M-019).

**E3. Make the login limit configurable per environment and show it in `/health`.**
- Change: `Settings`, `identity/router.py`. Prove with a test using a smaller limit.
- Trap: `limiter()` caches the first limit by name - decide how a changed setting takes effect.

## Intermediate (1-2 h)
**E4. Outbox retention: delete `done` events older than N days.**
- Change: a function in `automation/worker.py` (or a separate CLI) using a bounded
  `DELETE ... WHERE status='done' AND processed_at < now - interval LIMIT` batch.
- Prove: test that `pending`/`failed` rows are never deleted.
- Trap: deleting in one huge transaction locks the table; batch it.

**E5. Alert on failed events.** Expose `GET /automation/outbox` counts as a metric (or log a
`warning` with the count each batch) and add a dashboard badge on the Tasks nav item.
- Prove: unit test of the threshold logic; screenshot of the badge.

**E6. Second reviewer for risky approvals.** Contact changes on documents with a `low`
indicator need approval by a *different* user.
- Change: new status, `documents.service.approve`, and a migration. Note the status column is
  `VARCHAR(20)` (`native_enum=False, length=20`): `awaiting_second_review` is 22 characters, so
  either widen the column in the migration or pick a shorter name.
- Prove: tests - same user cannot complete both steps; concurrent second approvals → one wins.
- Trap: race between the two approvals - lock the row in both steps.

**E7. Return `Retry-After` in the UI.** When the API returns 429, show "try again in N s".
- Change: `frontend/src/lib/api/client.ts` (keep `Retry-After`), the actions' error mapping.
- Prove: Vitest for the message formatter; Playwright for the login form.

## Advanced (half a day)
**E8. Run the worker as 3 replicas and measure.** `docker compose up -d --scale worker=3`,
insert 1,000 synthetic events, measure time to drain and confirm every event `attempts = 1`.
- Prove: write the numbers in PROGRESS.md (observed, with machine details).
- Trap: claiming throughput numbers without the setup that produced them.

**E9. Shared rate limiting across API instances.** Replace the in-memory `RateLimiter` with a
PostgreSQL-backed (or Redis-backed) counter behind the same interface.
- Prove: two app instances in tests share one budget.
- Discuss: why this is the moment Redis becomes justified (DD-011, DD-039).

**E10. Calibrate the confidence indicator.** Label 100 synthetic documents (correct/incorrect
after review), compute per-level accuracy, and only then decide whether "high" can skip a
field-by-field check. Explain why a reliability diagram needs far more than 13 examples.

**E11. Nonce-based CSP.** Generate a per-request nonce in `frontend/src/proxy.ts`, remove
`'unsafe-inline'` from `script-src`, and measure what happens to the static shell (pages
become dynamic). Write up the trade-off.

**E12. Event for external side effects.** Add an "email reminder" rule that calls a fake HTTP
service. Make it idempotent at the receiver (send the outbox event id as an idempotency key)
and show what happens when the worker crashes after the HTTP call but before commit.

## Debugging drills (15 min each, from real bugs in MISTAKES.md)
- Re-introduce `Patient.date_of_birth == "1985-02-03"` and run the suite on SQLite, then on
  PostgreSQL. Why does only one fail? (M-025)
- Remove the negation check from `normalise("urgency")` and run the eval with Ollama. Which
  number moves? (M-023)
- Comment out `import app.main` in `app/seed.py`, reseed, run the worker once. Why is there
  nothing to process? (M-026)
- Open the console on `http://127.0.0.1:3000` in dev mode and click a button. Why does nothing
  happen? (M-028)
