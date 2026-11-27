# Project mastery

Living document. Pitches and resume bullets describe **only verified, implemented features**
and are updated at each milestone.

## Two-minute recruiter explanation (current: after M5)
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

## Resume bullets (verified as of M5 — 2026-11-27)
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

*(Do not claim "CI pipeline" as working until it has run green on GitHub. Do not claim
E2E-tested UI until Playwright tests exist. When quoting evals, say "synthetic" and give the
set size (RAG: 22 questions; agents: 27 routing / 6 extraction messages).)*

## Known limitations (current)
CI never run on GitHub yet; no automated E2E browser tests; no CSP/security headers on the
console; Ollama provider not tested against a live model; clinic hours in UTC only (the UI
shows UTC everywhere); no login rate limiting; no refresh tokens/revocation; offset
pagination; `ilike` search not indexed; app uses the DB superuser in dev. Assistant: small
single-author eval (document-level), no faithfulness scoring, rule-based guardrails,
10–30 s local generation without streaming, no rate limit on `/assistant/ask`.
Agents: no conversation memory, small-model routing weak on chit-chat, small single-author
eval, no rate limit on `/agents/chat`, only booking proposals (no cancel/reschedule yet).

## Future improvements (beyond the 7-day MVP)
FHIR integration, per-clinic timezones, recurring availability templates, waitlist +
auto-fill on cancellation, SMS/email reminders, ABAC (providers see only their patients),
OpenTelemetry tracing, multi-tenant clinics.
