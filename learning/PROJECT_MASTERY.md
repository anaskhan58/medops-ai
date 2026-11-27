# Project mastery

Living document. Pitches and resume bullets describe **only verified, implemented features**
and are updated at each milestone.

## Two-minute pitch (FINAL - feature freeze after M7)
"MedOps AI is an operations platform for a clinic's front office, built on synthetic data and
deliberately with no clinical advice. Staff schedule appointments without double-booking -
the database itself refuses overlapping bookings, and I proved that with a concurrency test.
They can ask policy questions and get answers only from the clinic's documents, with
citations. They can type requests like 'book Maya with Dr Rao tomorrow at 2' to an agent that
prepares the booking and waits for a person to confirm. Incoming paperwork - referrals,
insurance cards, contact changes - is classified and extracted, mostly by rules and by a local
model only where rules fall short; every document waits for human approval, and approvals
trigger follow-up tasks through a transactional outbox and a background worker. It runs as a
Docker Compose stack with health checks, rate limits, security headers and an end-to-end
browser test suite. What I'm proudest of is that every number I quote was measured, including
the ones that show where the AI is weak."

## Five-minute demo script (Docker stack, http://localhost:3001)
| Min | Do | Say |
|---|---|---|
| 0:00 | `docker compose ps` - 4 services healthy/up | "Same image runs API and worker; migrate ran once and exited." |
| 0:30 | Sign in as staff → dashboard | "The browser never sees the token: httpOnly cookie, server-to-server calls." |
| 1:00 | Documents → *Referral (labelled)* sample → Classify | "0 model calls: rules handled it. Indicator is a checklist with reasons, not a probability." |
| 1:45 | *Prompt injection* sample | "Instruction-like text → model disabled, indicator low, still needs review." |
| 2:15 | Back to the referral → *Another patient, by MRN* → Approve | "One transaction: document, audit row, outbox row." |
| 2:45 | Tasks (as admin) → *Book a … appointment* task + Automation outbox panel | "The worker claimed the event with SKIP LOCKED; idempotency key means a redelivery can't duplicate this task." |
| 3:30 | Agent → "book … tomorrow at 10" → Confirm | "Agents propose, people confirm; the booking service re-checks everything under a lock." |
| 4:15 | Assistant → a policy question, then a medication question | "Cited answer; the medical question is refused before any model call." |
| 4:45 | Close on PROGRESS.md eval tables | "Rules only vs rules + model, including the two wrong values the model produced before I fixed them." |

## Two-minute recruiter explanation (after M5)
*Add after the M4 paragraph:* "On top of that there's an operations agent: staff type things
like 'book Maya Okafor with Dr Rao tomorrow at 2pm' or 'what's our no-show rate?' and a
supervisor sends it to the right specialist. The booking agent never books by itself — it
prepares the booking and a person clicks Confirm, which runs the same safety checks as the rest
of the system. Most requests are understood instantly without AI; the local model is only used
for messy phrasing, and I measured exactly where it helps and where it doesn't."

## Two-minute recruiter explanation (after M4)
*Add after the M3 paragraph:* "I've also built an AI assistant for front-desk staff. It
answers questions about clinic policies — cancellations, registration, billing — using only
the clinic's own documents, and shows exactly which passage each answer came from. It refuses
medical questions before any AI model is involved, and it runs entirely on local models, so no
data leaves the machine. I measured it: with real embeddings it finds the right document first
95% of the time on my test set, and I documented where it still makes mistakes."

## Two-minute recruiter explanation (after M3)
*Add after the M2 version below:* "There's now a working admin console in Next.js and
TypeScript: staff log in, see live clinic metrics, search and register patients, and book
appointments in three steps. Login tokens never reach the browser's JavaScript — the web
server holds them — and if two staff grab the same slot at once, the second gets a clear
message and a refreshed list instead of a double-booking."

## Two-minute recruiter explanation (after M2)
"MedOps AI is a healthcare *operations* platform I'm building — think of the admin side of a
clinic: registering patients, scheduling appointments, answering policy questions, processing
paperwork. It uses synthetic data only and deliberately does no diagnosis.

So far I've built the backend in Python and FastAPI on PostgreSQL: secure login with role-based
permissions for admins, front-desk staff and clinicians; patient records with search; and a
scheduling engine that prevents double-booking for both doctors and patients. I didn't just
check for conflicts in code — I proved with a concurrency test that code alone lets the same
patient be booked five times at once, then fixed it with database-level constraints so it's
impossible. There's a dashboard API with no-show rates and clinician utilization, an audit
trail for every change, database migrations, and 48 automated tests at 92% coverage.

Next I'm adding PostgreSQL, a Next.js admin dashboard, and the AI layer: a retrieval-augmented
assistant for administrative questions and a multi-agent system that can book appointments
through the same validated business logic, with human confirmation."

## Five-minute technical explanation (outline — expands each milestone)
1. **Problem & constraints** (30 s): clinic ops, synthetic data, no clinical advice, 7-day sprint.
2. **Architecture** (60 s): modular monolith; router → service → model; core cross-cutting
   layer; why not microservices.
3. **Scheduling deep dive** (90 s): half-open intervals, overlap query on composite indexes,
   provider row lock, then the patient-side race the lock can't cover → PostgreSQL exclusion
   constraints (`btree_gist`, `tsrange '[)'`, partial on scheduled), measured with a negative
   control (5/5 double-bookings without, 1 with). FSM for status, O(S+A) availability sweep.
3e. **Agents** (60 s): LangGraph guard → route → specialists; rules-first + JSON-schema LLM
   fallback; proposals + locked atomic confirmation; eval table (rules vs LLM); the
   optional-keys bug and how it was proven.
3d. **RAG assistant** (60 s): guard → embed → pgvector HNSW top-k → calibrated threshold →
   grounded prompt → citation verification → output guard; eval numbers for mock vs nomic;
   per-provider thresholds; what it still gets wrong.
3c. **Console** (45 s): Next.js 16 BFF — httpOnly session, server-to-server API calls,
   static shell + streamed data, URL-driven state, generated API types with CI drift check,
   stale-slot 409 handled with `refresh()`.
3b. **Data platform** (45 s): Docker Compose Postgres 17 + pgvector, Alembic migrations as a
   release step, drift test, suite on SQLite + Postgres, CI with a Postgres service container.
4. **Security** (45 s): bcrypt, pinned-algorithm JWT, enumeration-resistant login, RBAC via
   dependency factory, audit without PHI.
5. **Engineering quality** (45 s): UTC column type, domain exceptions, event bus, 36 tests incl.
   attack cases, mock LLM for deterministic AI tests.
6. **Honest gaps & next** (30 s): SQLite-only so far, no rate limiting, JWT revocation.

## Architecture whiteboard walkthrough
Draw in this order (≈ 3 min):
1. Box `Client` → arrow `HTTPS + JWT` → big box `FastAPI app`.
2. Inside: horizontal band `core` (config, security, deps, events, db); four columns
   `identity | patients | scheduling | audit`, each with three stacked layers router/service/model.
3. Arrow from services down to cylinder `PostgreSQL 17 + pgvector (Docker)`; beside it a small
   box `Alembic` with an arrow into the DB labelled "release step".
4. From `scheduling.service` a dashed arrow `appointment.booked` → `EventBus` → `audit handler`
   → back into the same DB transaction (circle it: "atomic").
5. Side box `LLMProvider` with `mock | ollama` (future agents plug in here); `analytics` column
   labelled "query templates — the only data the analytics agent may touch".
6. Race condition: two arrows into `book_appointment`; lock icon on the `providers` row; inside
   the DB cylinder write `EXCLUDE (provider =, time &&)` and `EXCLUDE (patient =, time &&)`.
   Say: "lock = provider race, constraint = patient race; measured both."

## Resume bullets - FINAL (each backed by a run recorded in PROGRESS.md / VERIFICATION_REPORT.md)
Pick 3-4. Numbers are from synthetic data and local runs; say so if asked.
- Built an agentic healthcare-operations platform (FastAPI, PostgreSQL/pgvector, LangGraph,
  Next.js 16) on synthetic data: scheduling, RAG policy assistant, multi-agent operations
  agent with human-confirmed actions, and document intelligence with mandatory human review.
- Implemented event-driven automation with a PostgreSQL transactional outbox and a
  `SELECT … FOR UPDATE SKIP LOCKED` worker (exponential backoff, dead-letter status, admin
  retry); business idempotency keys gave one effect per business fact - verified with 4
  concurrent workers × 40 events (each processed once) and a duplicate-event race test.
- Designed rules-first document extraction with a schema-constrained local-LLM fallback,
  grounding checks and a prompt-injection tripwire; on a 13-document synthetic set the model
  raised correct fields from 41/59 (rules only) to 55/59 with zero wrong-but-valid values,
  after eval-driven fixes removed two such errors.
- Eliminated appointment double-booking under concurrency with PostgreSQL exclusion
  constraints layered on row locks (5/5 concurrent same-patient bookings succeeded without
  the constraint, exactly 1 with it).
- Shipped a Docker Compose deployment (migrate/api/worker/web, non-root images, liveness and
  readiness probes, JSON logs without patient data, rate limiting, CSP/security headers) with
  a backup/restore drill and Playwright end-to-end tests; 218 backend tests on PostgreSQL
  (93 % coverage).

### Earlier bullets (still true; verified as of M5)
- Built a FastAPI + PostgreSQL modular-monolith backend for a healthcare-operations platform
  (synthetic data) with JWT authentication and role-based access control across admin, staff
  and clinician roles.
- Eliminated appointment double-booking under concurrency with PostgreSQL exclusion
  constraints (GiST, half-open `tsrange`) layered on row-level locking; a multi-threaded test
  showed 5 of 5 concurrent same-patient bookings succeeding without the constraint and exactly
  1 with it.
- Implemented a scheduling engine with clinic-hour rules, a status state machine, and an
  O(S+A) sweep-line availability algorithm; plus a dashboard API for no-show rate,
  cancellation rate and clinician utilization.
- Set up Docker Compose (PostgreSQL 17 + pgvector), Alembic migrations with a model-drift test,
  and a 48-test pytest suite (92% coverage) covering security attacks (token tampering,
  `alg=none`, user enumeration), migrations and race conditions.

- Built a Next.js 16 / React 19 / TypeScript admin console using a backend-for-frontend
  pattern: JWT kept in an httpOnly cookie and API calls made server-to-server, with streamed
  server rendering, open-redirect protection, and TypeScript types generated from the FastAPI
  OpenAPI schema.

- Built a retrieval-augmented admin assistant (FastAPI, PostgreSQL pgvector with HNSW, local
  Ollama models) that answers only from clinic policy documents with verified citations,
  refuses clinical and emergency questions before any model call, and never logs question
  text; measured 0.95 hit@1 / 1.00 hit@4 / 0.98 MRR on a 22-question synthetic evaluation set
  and calibrated per-model relevance thresholds from score distributions.

- Built a LangGraph multi-agent operations agent (supervisor routing to scheduling, analytics
  and RAG specialists) with human-in-the-loop booking: agents create proposals that a person
  confirms, executed atomically under a row lock through the existing booking service; a
  rules-first parser with a JSON-schema-constrained local-LLM fallback raised patient-name
  extraction from 3/6 to 6/6 on a synthetic test set while keeping most requests to zero model calls.

*(CI: green on GitHub since 2026-11-27 - you may say "GitHub Actions CI with SQLite and
PostgreSQL test jobs and an API-contract drift check". E2E: 6 Playwright
tests, run locally against Docker - not in CI. When quoting evals, say "synthetic" and give the
set size (RAG: 22 questions; agents: 27 routing / 6 extraction messages; documents: 13).
Never claim uptime, production use, compliance (HIPAA etc.) or scalability numbers.)*

## Limitations (FINAL, after M7)
- Never deployed to a server (public GitHub repo + green CI only); E2E and Docker builds are
  verified locally, not in CI.
- Single instance of each service; in-process rate limits; no metrics/alerting; no outbox
  retention job; manual backups with RPO = last dump.
- Documents: plain text only (no PDF/OCR); 13-document single-author eval that also guided the
  fixes (not held out); uncalibrated indicator; heuristic injection tripwire.
- Agents/RAG: small evals, no conversation memory, weak small-model routing on chit-chat,
  no streaming, rule-based guardrails.
- Security: no refresh tokens/revocation, `'unsafe-inline'` CSP, app uses the DB superuser in
  dev, no encryption beyond the database's, not compliance-assessed.
- Clinic hours in UTC only; offset pagination; unindexed `ilike` search.

## Known limitations (as of M5, kept for history)
CI never run on GitHub yet; no automated E2E browser tests; no CSP/security headers on the
console; Ollama provider not tested against a live model; clinic hours in UTC only (the UI
shows UTC everywhere); no login rate limiting; no refresh tokens/revocation; offset
pagination; `ilike` search not indexed; app uses the DB superuser in dev. Assistant: small
single-author eval (document-level), no faithfulness scoring, rule-based guardrails,
10–30 s local generation without streaming, no rate limit on `/assistant/ask`.
Agents: no conversation memory, small-model routing weak on chit-chat, small single-author
eval, no rate limit on `/agents/chat`, only booking proposals (no cancel/reschedule yet).

## Future improvements (beyond the 7-day MVP)
Near term: run CI on GitHub; metrics + alerting on failed outbox events and worker lag;
outbox/audit retention; second-person approval for risky changes; PDF/OCR intake; a larger,
held-out document eval and indicator calibration; refresh tokens + revocation; least-privilege
DB roles; nonce-based CSP. Later: FHIR integration, per-clinic timezones, waitlist auto-fill,
SMS/email reminders (with receiver-side idempotency), ABAC, OpenTelemetry tracing,
multi-tenant clinics, shared rate limiting when scaled out.
