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

## DD-020 Vectors in PostgreSQL (pgvector), not a separate vector database
42 chunks today, maybe thousands later: well within pgvector. One database means joins with
documents, transactional re-indexing, the same backups/RBAC, and nothing new to operate.
Revisit at millions of vectors or when vector traffic must scale separately.

## DD-021 Section-based chunking without overlap
These policy documents are organised as short self-contained `##` sections, so a section is
the natural answer unit. Oversized sections split at paragraph, then sentence, boundaries
(≤120 words). A "Document — Section" header is prepended to the embedded text. Overlap
mainly helps when chunks cut through running prose, which these don't. The chunker version
is part of the content hash, so changing the logic forces a re-index.

## DD-022 Rule-based input + output guardrails
Deterministic, explainable, ~0 ms, and refused questions never reach a model (no PHI sent,
no cost). Measured 19/19 on the guardrail set. Weaknesses: paraphrases can slip through and
keywords can over-refuse ("Do you charge for treatment?"). Planned second layer: a small
classifier or LLM judge — in addition to, not instead of, the rules.

## DD-023 Per-provider similarity threshold, calibrated, recall-first
Cosine scores are not comparable across embedding models (mock answerable ≥ 0.204 vs Ollama
≥ 0.668), so thresholds are per provider. Both were set to keep 100 % of answerable eval
questions; out-of-scope questions that pass are caught by the model's required
"couldn't find that" sentinel. Re-calibrate whenever documents or models change.

## DD-024 Never mix embedding spaces
Every chunk stores its `embedding_model`; retrieval filters by the current provider's id;
ingestion re-embeds a document when the model id changes. Comparing vectors from two models
gives meaningless similarities without any error — this makes that impossible.

## DD-025 Citations are verified, not trusted
The model must cite `[n]`; the server strips any `[n]` outside the passages it was given and
reports `grounded`. The UI links each citation to its source text. This does not prove the
sentence is faithful to the passage (we observed one paraphrase slip with llama3.2) —
faithfulness scoring is future work.

## DD-026 Audit metadata, never content
`assistant.asked` records status, grounded, source count, top score and model — not the
question or answer, which may contain patient details typed by staff.

## DD-027 Deterministic first, LLM for the long tail
Rules handle clear requests instantly (24/27 routing, 6/6 dates and times on the eval set, 0
model calls); the LLM is called only for fields/intents the rules could not determine
(observed: 1 call, ~20 s on this laptop). Reasons: a 3B local model is slow and imperfect; rules
are testable and free. Cost: rules need maintenance and miss phrasing they don't know — which
is exactly what the fallback covers (patient 3/6 → 6/6).

## DD-028 Human-in-the-loop via a proposals table, not LangGraph interrupts
LangGraph `interrupt()` needs a checkpointer (persisted graph state) and resumes the graph.
Here the "resume" is just "run the booking service", so a `agent_proposals` row is simpler,
durable across restarts, queryable, auditable, and independent of the agent framework. The
graph stays stateless per request.

## DD-029 Required-but-nullable structured-output schemas
Observed: with optional fields, Ollama's constrained decoding let llama3.2 omit keys
(`clinician` never returned; `patient` dropped after an unrelated call). Making every key
required (value may be null) forces an explicit decision per field: 5/5 identical outputs.

## DD-030 The LLM extracts phrases; code produces values
The model returns "next Tuesday", "2pm", "the skin doctor"; `parse_date`, `parse_time` and the
resolvers turn those into dates, times and database ids. A model can't invent an impossible
date, a non-existent clinician, or skip a validation rule.

## DD-031 Atomic, locked confirmation
`confirm_proposal`: `SELECT … FOR UPDATE` on the proposal → status/expiry/ownership checks →
`book_appointment(commit=False)` → proposal `confirmed` → one commit. Two simultaneous confirms:
exactly one books (tested on PostgreSQL). The DB overlap constraint would stop a second
appointment anyway; the lock keeps the proposal's own status correct.

## DD-032 Small-model routing is advisory and side-effect-free
llama3.2 misroutes chit-chat (e.g. "tell me a joke" → analytics). Accepted because no route can
change data without human confirmation, and rules route the meaningful requests. A larger model
or a trained classifier would be the upgrade path.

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

## DD-033 Transactional outbox in PostgreSQL, not a message broker (M6)
- **Decision:** automation events are rows in `outbox_events`, written by an event-bus handler
  inside the business transaction; a worker polls with `FOR UPDATE SKIP LOCKED`.
- **Why:** atomic with the change (no dual-write problem), no new infrastructure, inspectable
  with SQL, retries and dead letters are columns.
- **Alternatives:** Kafka/RabbitMQ/Redis streams (another system to run and still needs an
  outbox for atomicity); Celery (same); `LISTEN/NOTIFY` (not durable on its own).
- **Cost:** polling latency (2 s) and DB load from polling; fine at this scale.

## DD-034 At-least-once delivery + business idempotency keys (M6)
- Exactly-once delivery is not achievable across a crash boundary without coupling; instead
  every effect is keyed by the business fact and the key is UNIQUE. A redelivered or duplicate
  event finds the task and does nothing. The UNIQUE constraint covers the race the
  application check cannot see (two workers, two duplicate events, same moment).

## DD-035 One event per transaction; failures recorded in a separate transaction (M6)
- Keeps a bad event from rolling back good ones, keeps locks short, and lets the failure be
  recorded even though the handler's transaction was rolled back. Exponential backoff with a
  cap; `failed` after 5 attempts so a poison event cannot loop forever.

## DD-036 Rules-first document extraction; the LLM fills gaps and must be grounded (M6)
- Labelled documents are handled by rules with zero model calls (35/35 fields in the eval).
  The model is called once, only for missing required fields, with a JSON schema; its values
  must appear in the text (grounding) and pass the same validators as rule output.
- **Alternative:** send every document to the model - slower (≈13 s per prose document
  locally), costs more with a hosted API, and widens the prompt-injection surface.

## DD-037 Confidence as a validation checklist, not a probability (M6)
- `high/medium/low` + reasons summarise which checks passed. Calibrating a probability needs
  labelled outcomes we do not have; presenting an uncalibrated number as "92 % confident"
  would mislead reviewers. The indicator orders the review queue; it never auto-approves.

## DD-038 Mandatory human review; never match a patient by name alone (M6)
- The cost of applying a wrong contact change to the wrong patient is far higher than the
  cost of one click. Matching uses MRN and/or name + date of birth; disagreements become
  `conflict`.

## DD-039 In-process rate limiting (M7)
- Sliding window per key in memory: enough for one API process, zero infrastructure. The
  documented limit: multiple instances need a shared counter (Redis would then be justified,
  per DD-011). Login is limited per email, not per IP, because behind the BFF all requests
  share one source address; per-IP limits belong at the reverse proxy.

## DD-040 OpenAI-compatible provider over plain HTTP, not a vendor SDK (M7)
- One adapter covers hosted APIs and local servers (Ollama `/v1`, vLLM, LM Studio); verified
  locally against Ollama with no paid calls. Remote model servers must use HTTPS.

## DD-041 Docker Compose for the local deployment (M7)
- `db`, one-shot `migrate`, `api`, `worker`, `web`; the API image doubles as the worker image.
  Kubernetes, service meshes and managed queues were deliberately not introduced.
