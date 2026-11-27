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
- **Revisit:** M2 runs the same suite against Postgres in CI (service container).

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
