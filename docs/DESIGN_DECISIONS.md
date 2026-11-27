# Design decisions (ADR-lite)

Format: context → decision → consequences → revisit when.

## DD-001 Modular monolith, not microservices
- **Context:** one developer, 7 days, features share data (appointments ↔ patients ↔ agents).
- **Decision:** single FastAPI app with domain modules (`identity`, `patients`, `scheduling`, `audit`).
- **Consequences:** + one deploy, one transaction across modules, simple debugging.
  − modules can't scale independently; discipline needed to keep boundaries.
- **Revisit when:** a module needs a different scaling profile (e.g. document OCR workers) or a
  separate team owns it.

## DD-002 SQLite for tests and Day-1 dev; PostgreSQL as target
- **Context:** Docker daemon off on Day 1; native Postgres credentials unknown.
- **Decision:** write DB-portable SQLAlchemy; tests use in-memory SQLite with `StaticPool`.
- **Consequences:** + tests need zero infrastructure, run in ~25 s.
  − SQLite ignores `SELECT ... FOR UPDATE` and has weaker typing; concurrency is not truly tested.
- **Update (M2):** PostgreSQL is now the default dev DB. SQLite remains for the fast default
  test run and no-Docker setups. The suite runs on both; 4 PostgreSQL-only tests are skipped on
  SQLite. CI runs both jobs.

## DD-003 UTC-everywhere with a custom `UTCDateTime` column type
- **Decision:** API accepts only timezone-aware datetimes (`AwareDatetime`), stores naive UTC,
  returns aware UTC. Naive values raise.
- **Why:** SQLite drops tz info while Postgres keeps it; mixing naive/aware datetimes raises
  `TypeError` on comparison at runtime. Fixing it at the column boundary makes every service
  see the same thing.
- **Limitation:** clinic hours are in UTC. Real clinics need a per-location IANA timezone
  (`zoneinfo`) and DST handling — listed future work.

## DD-004 Overlap check under a provider row lock
- **Problem:** check-then-insert race: two requests both see "free" and both insert.
- **Decision:** `SELECT provider ... FOR UPDATE` serialises bookings per provider on Postgres.
- **Alternatives:** (a) Postgres exclusion constraint on `tstzrange` — strongest, DB-level, but
  Postgres-only; planned for M2. (b) Serializable isolation + retry. (c) Optimistic concurrency
  with a version column. (d) Distributed lock in Redis — unnecessary with one DB.
- **Note:** the patient-side double-booking check is *not* covered by the provider lock (two
  different providers, same patient, concurrently). The exclusion constraint approach covers both.
- **Update (M2) — implemented both layers, and measured why:** exclusion constraints on
  provider *and* patient (migration `b7e2c91d4a10`); `IntegrityError` with an `ex_appointments_*`
  constraint name → `ConflictError` (409). Negative control, 15 trials × 5 threads: patient
  constraint dropped → 5/5 bookings succeeded every trial; present → exactly 1. Provider
  constraint dropped (lock only) → exactly 1. So the lock is sufficient for the provider side,
  the constraint is *necessary* for the patient side, and both stay for defence in depth.

## DD-012 Schema owned by Alembic, never by the running app
- **Decision:** no `create_all` at startup; `alembic upgrade head` is an explicit step.
  `/health` exposes the current revision.
- **Why:** with several app instances, startup DDL races; schema changes need review,
  ordering and rollback; production DB users shouldn't need DDL rights.
- **Guard:** a test fails if models and migrations drift (`alembic.autogenerate.compare_metadata`).

## DD-013 Dashboard metrics as fixed query functions ("templates")
- **Decision:** `analytics.service` exposes a small set of parameterised queries; no ad-hoc SQL.
- **Why:** dashboard and (M5) analytics agent share one vetted, RBAC-checked, PHI-free surface.
  An LLM choosing among 4 functions is far safer and more testable than an LLM writing SQL.
- **Trade-off:** less flexible — new questions need a new function. Accepted.
- Daily bucketing is done in Python (portable across SQLite/Postgres; bounded to 7 days).
  At larger scale: `date_trunc` in SQL or a materialized view refreshed periodically.

## DD-015 Backend-for-frontend: JWT in an httpOnly cookie, server-to-server API calls
- **Options:** (a) SPA stores JWT in `localStorage` and calls FastAPI directly; (b) JWT in a
  cookie set by FastAPI (needs CORS + credentials + CSRF handling across origins); (c) Next.js
  server holds the session cookie and proxies every call (chosen).
- **Why (c):** token unreadable by JavaScript (XSS can't steal it), no CORS, API address and
  internal errors never reach the browser, one place (`apiFetch`) for auth/error handling.
- **Costs:** one extra hop (browser → Next → FastAPI); Next server becomes part of the
  request path; still no revocation (DD-007). CSRF: `SameSite=Lax` cookie + Next.js Server
  Actions only accept same-origin POSTs.

## DD-016 Keep Cache Components (static shell + streamed per-user data)
- create-next-app 16 enables it; docs say it becomes default-only in the next major.
- Rule applied everywhere: runtime data (cookies, `searchParams`, API, clock) only inside
  `<Suspense>`; `await connection()` before `new Date()`. **No `"use cache"` on patient data**
  — freshness and no cross-user cache sharing matter more than speed here.
- Benefit: instant shell/navigation; costs: discipline, and dev-only errors when violated
  (we hit one — MISTAKES.md M-010).

## DD-017 URL as UI state, GET forms for reads
Search, filters, pagination and booking steps are query params. Works without client JS,
shareable/bookmarkable, browser back button works, server components can render directly
from the URL. Mutations only via Server Actions. Trade-off: more full re-renders than a
client-state SPA; acceptable for an admin console.

## DD-018 Generated API types + CI drift check
`openapi.json` and `schema.d.ts` are committed and regenerated in CI; any backend schema
change not propagated to the frontend fails the build. Cost: one codegen step to remember
(documented in CLAUDE.md).

## DD-019 Round once, at presentation
The API returns exact ratios; the UI formats. Rounding in both places double-rounds
(22/201 = 10.945% → 0.1095 → "11.0%" instead of "10.9%"). Found by a unit test.

## DD-014 Local DB on 127.0.0.1:5433
- 5433 avoids the natively installed PostgreSQL on 5432; binding to 127.0.0.1 keeps the dev DB
  off the network. URLs use `127.0.0.1`, not `localhost` (IPv6 `::1` stalled — MISTAKES M-006),
  and every connection has a 5 s `connect_timeout` so failures surface instead of hanging.

## DD-005 Half-open intervals `[start, end)`
Back-to-back appointments (10:00–10:30, 10:30–11:00) must not conflict. Overlap test:
`a.start < b.end AND b.start < a.end`.

## DD-006 Synchronous in-process event bus
- **Decision:** handlers run inside the request's transaction.
- **+** atomic: audit row and business change commit together. **−** handlers add latency;
  failures roll back the business change; no cross-process delivery.
- **Revisit (M6):** transactional outbox table + background worker for automations
  (at-least-once delivery, idempotent handlers).

## DD-007 JWT access tokens (stateless), no refresh tokens yet
- **+** no session store, horizontally scalable. **−** cannot revoke before expiry (60 min).
- **Revisit:** refresh tokens + rotation + denylist (Redis/DB) before any real deployment.

## DD-008 Domain exceptions instead of HTTPException in services
Services stay framework-free (callable from agents, CLI, workers). One handler maps
`NotFoundError→404`, `ConflictError→409`, `BusinessRuleError→422`.

## DD-009 LLM provider as a Strategy with a deterministic mock
Agents depend on `LLMProvider`. `MockLLMProvider` makes agent/RAG tests deterministic and free;
`OllamaProvider` runs local models. Hosted providers (OpenAI/Anthropic) are one class away.

## DD-010 UUID primary keys
Non-guessable ids in URLs (no `/patients/1,2,3` enumeration), generated client-side without a
DB round-trip. Cost: 16 bytes vs 8, random inserts fragment B-tree indexes (UUIDv7 would fix
ordering — future).

## DD-011 Redis deferred
No feature in M1 needs shared cross-process state. Adding it now = one more service to run and
explain with no benefit. Candidates later: rate limiting across instances, token denylist, job queue.
