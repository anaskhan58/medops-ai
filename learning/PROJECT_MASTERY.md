# Project mastery

Living document. Pitches and resume bullets describe **only verified, implemented features**
and are updated at each milestone.

## Two-minute recruiter explanation (current: after M1)
"MedOps AI is a healthcare *operations* platform I'm building — think of the admin side of a
clinic: registering patients, scheduling appointments, answering policy questions, processing
paperwork. It uses synthetic data only and deliberately does no diagnosis.

So far I've built the backend foundation in Python and FastAPI: secure login with role-based
permissions for admins, front-desk staff and clinicians; patient records with search; and a
scheduling engine that prevents double-booking for both doctors and patients, enforces clinic
hours, and computes free slots efficiently. Every change is recorded in an audit trail through
an internal event system. It has 36 automated tests.

Next I'm adding PostgreSQL, a Next.js admin dashboard, and the AI layer: a retrieval-augmented
assistant for administrative questions and a multi-agent system that can book appointments
through the same validated business logic, with human confirmation."

## Five-minute technical explanation (outline — expands each milestone)
1. **Problem & constraints** (30 s): clinic ops, synthetic data, no clinical advice, 7-day sprint.
2. **Architecture** (60 s): modular monolith; router → service → model; core cross-cutting
   layer; why not microservices.
3. **Scheduling deep dive** (90 s): half-open intervals, overlap query on composite indexes,
   provider row lock for the race condition, FSM for status, O(S+A) availability sweep.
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
3. Arrow from services down to cylinder `PostgreSQL` (SQLite in tests).
4. From `scheduling.service` a dashed arrow `appointment.booked` → `EventBus` → `audit handler`
   → back into the same DB transaction (circle it: "atomic").
5. Side box `LLMProvider` with `mock | ollama` (future agents plug in here).
6. Mark the race condition: two arrows into `book_appointment`, a lock icon on `providers` row.

## Resume bullets (verified as of M1 — 2026-11-27)
- Built a FastAPI modular-monolith backend for a healthcare-operations platform (synthetic data)
  with JWT authentication and role-based access control across admin, staff and clinician roles.
- Implemented an appointment scheduling engine with provider- and patient-level double-booking
  prevention (half-open interval overlap queries on composite indexes, row-level locking),
  clinic-hour rules, a status state machine, and an O(S+A) sweep-line availability algorithm.
- Designed an in-process domain event bus that writes an atomic, PHI-free audit trail for
  every state change.
- Wrote 36 pytest API/unit tests including security cases (token tampering, expiry,
  `alg=none` forgery, user-enumeration resistance), all passing.

*(Do not add AI/RAG/agent bullets until those milestones are implemented and tested.)*

## Known limitations (current)
SQLite only so far; concurrency guarantee untested on Postgres; patient-side race across
providers; clinic hours in UTC only; no login rate limiting; no refresh tokens/revocation;
offset pagination; `ilike` search not indexed; `create_all` instead of migrations; no frontend;
no AI features yet.

## Future improvements (beyond the 7-day MVP)
FHIR integration, per-clinic timezones, recurring availability templates, waitlist +
auto-fill on cancellation, SMS/email reminders, ABAC (providers see only their patients),
OpenTelemetry tracing, multi-tenant clinics.
