# Code walkthrough

Read in this order. Each section uses the per-feature template:
what · business problem · data flow · key files · why this tech · alternatives · trade-offs ·
complexity · failure scenarios · debugging · security · scalability.

---
## Feature 1 — Authentication & RBAC (M1)
**What:** email/password login returns a JWT; every protected route resolves the user from the
token and checks the role.
**Business problem:** front-desk staff, clinicians and admins need different powers; every
action must be attributable to a person (audit).

**Data flow:** `POST /auth/login` → `identity/router.login` → `service.authenticate` (DB lookup
+ bcrypt) → `security.create_access_token` → client stores token → later request →
`deps.get_current_user` decodes token → `db.get(User, sub)` → `require_roles` → handler.

**Key code**
- `app/core/security.py` — `hash_password`, `verify_password`, `DUMMY_HASH`,
  `create_access_token`, `decode_access_token` (pinned algorithm, required claims, `type` check).
- `app/core/deps.py` — `get_current_user`, `require_roles(*roles)` (a *dependency factory*:
  returns a new function closed over `roles`), aliases `AdminUser`, `OpsUser`.
- `app/modules/identity/service.py` — `authenticate` (timing-equalised), `create_user`.

**Why:** stateless JWT needs no session store; bcrypt is the standard slow hash.
**Alternatives:** server sessions in DB/Redis (easy revocation), OAuth2/OIDC provider
(Auth0, Keycloak — delegated identity, MFA for free), RS256 keys if other services verify tokens.
**Trade-offs:** can't revoke a JWT early; role changes take effect on next request (we re-load
the user from DB each request, so deactivation *is* immediate — a deliberate choice costing one
indexed PK lookup per request).
**Complexity:** bcrypt is intentionally ~100 ms+ per check (cost factor 12) — that's the point.
**Failure scenarios:** wrong secret across instances → all tokens 401; clock skew → premature
expiry; leaked secret → anyone can mint admin tokens (rotate secret, which logs everyone out).
**Debugging:** decode a token at jwt.io-like tools *locally* (never paste real tokens online);
check `exp`, `sub`; 401 vs 403 tells you authN vs authZ.
**Security:** see docs/SECURITY.md. **Scalability:** stateless → any instance can verify.

---
## Feature 2 — Patients (M1)
**What:** CRUD + search + pagination for synthetic patient admin records; MRN generated server-side.
**Business problem:** registration desk needs to find/create patients fast and avoid duplicates.
**Key code:** `patients/service.py` — `list_patients` (`ilike` OR-search, count via subquery,
stable ordering incl. `id` tie-breaker), `_new_mrn` (random + collision retry),
`update_patient` (`model_dump(exclude_unset=True)` = true PATCH semantics).
**Alternatives:** keyset (cursor) pagination instead of offset — offset gets slow at deep pages
(`OFFSET 100000` still scans 100k rows) and shifts if rows are inserted; full-text search
(`tsvector`) or trigram index (`pg_trgm`) for fuzzy names.
**Complexity:** `ilike '%x%'` can't use a B-tree index → O(n) scan; fine for thousands, not
millions (fix: `pg_trgm` GIN index).
**Failure scenarios:** duplicate person registered twice (no dedupe yet — future: match on
name+DOB); MRN collision (handled by retry, unique constraint as backstop).
**Security:** audit stores *which* fields changed, never values (PHI minimisation).

---
## Feature 3 — Scheduling (M1) ⭐ best interview material
**What:** providers, booking with conflict detection, status state machine, availability.
**Business problem:** double-booked clinicians and patients waste capacity and damage
experience; staff need to see free slots instantly.

**Booking algorithm (`scheduling/service.book_appointment`)**
1. Normalise to UTC; `end = start + duration`.
2. `_validate_slot`: future, weekday, inside clinic window.
3. Lock provider row (`with_for_update`) → serialises concurrent bookings for that provider.
4. Overlap query: status = scheduled AND `start_at < new_end` AND `end_at > new_start` AND
   (same provider OR same patient). Uses `(provider_id, start_at)` / `(patient_id, start_at)` indexes.
5. Insert, flush, publish `appointment.booked`, commit (audit row in same transaction).

**Availability (`service.availability`)** — sweep line. Slots are generated in order; bookings
come sorted and are non-overlapping, so a single pointer `i` only moves forward.
Time **O(S + A)** after the DB sort (A log A in the DB, or O(A) via the index), space O(S).
Naive alternative: for each slot scan all bookings = O(S·A).

**State machine:** `ALLOWED_TRANSITIONS` dict; `change_status` rejects illegal moves (422) and
emits `appointment.<status>` events.

**Alternatives:** DB exclusion constraint (planned), slot-table model (pre-create every slot row,
book = UPDATE ... WHERE free — simple locking, but rigid durations), calendar libraries (RRULE)
for recurring schedules.
**Failure scenarios:** race on patient-side overlap across two providers (documented gap);
timezone misuse (blocked by `AwareDatetime` + `UTCDateTime`); clinic hours change while future
bookings exist (no re-validation — future work).
**Debugging:** reproduce with explicit ISO datetimes incl. `Z`; check `status` filter (cancelled
appointments intentionally don't block).
**Scalability:** per-provider lock means bookings for different providers never block each
other; hot provider = serialised but that's correct behaviour.

---
## Feature 4 — Event bus & audit (M1)
**Key code:** `core/events.py` (`DomainEvent` frozen dataclass, `EventBus.subscribe/publish`,
wildcard `*`), `audit/handlers.py` (`write_audit_log`, `register`), wired in `main.create_app`.
**Why sync in-transaction:** atomicity — no committed change without its audit row.
**Alternatives:** DB triggers (DB-specific, hidden logic), outbox + worker (async, scalable),
message broker (Kafka/RabbitMQ/Redis Streams).
**Failure:** handler exception → whole request rolls back (safe but couples availability).

---
## Feature 5 — LLM provider abstraction (M1, used from M4)
`llm/base.LLMProvider` (abstract `complete`, `embed`) · `llm/mock.MockLLMProvider`
(deterministic echo; **feature-hashing embeddings**: each word hashed to one of 256 buckets with
a ±1 sign, then L2-normalised — same words ⇒ same vector, *no* synonym understanding) ·
`llm/ollama.OllamaProvider` (`/api/chat`, `/api/embed` via httpx, errors wrapped in
`LLMProviderError`) · `llm/factory.get_llm_provider` (`match` on settings).
**Why:** tests must be deterministic and free; vendors change; local models keep synthetic
"PHI" on-machine.

---
## Feature 6 — PostgreSQL, migrations and the DB-level overlap guard (M2) ⭐
**What:** Postgres 17 + pgvector in Docker; Alembic owns the schema; exclusion constraints make
double-booking impossible at the database level.
**Business problem:** a double-booked clinician or patient is a real operational failure; app
checks alone fail under concurrent requests (we measured it).

**Data flow (booking, now):** service check under provider lock → `INSERT` → Postgres evaluates
`ex_appointments_provider_no_overlap` and `ex_appointments_patient_no_overlap` using their GiST
indexes → on violation psycopg raises `ExclusionViolation` → SQLAlchemy wraps as
`IntegrityError` → `book_appointment` reads `exc.orig.diag.constraint_name`, rolls back, raises
`ConflictError` → 409. Any *other* integrity error is re-raised (not disguised as a conflict).

**Key code**
- `migrations/versions/..._db_level_overlap_guard.py` — extensions + constraints, dialect-guarded.
- `migrations/env.py` — URL from settings, `render_item` for `UTCDateTime`, shared-connection
  mode for tests, `render_as_batch` for SQLite, connect timeout.
- `scheduling/service.py` — `_violated_constraint`, the `try/except IntegrityError` around `flush`.
- `tests/conftest.py` — migrations build the test schema; `_test` name guard; truncate per test.
- `tests/test_concurrency.py` — `_race()` with `threading.Barrier`.

**Alternatives:** SERIALIZABLE isolation + retry loop (no schema change but retries everywhere);
advisory locks keyed by patient id (works, but every code path must remember to take them);
slot table with unique (provider, slot) (simple, but fixed durations).
**Complexity:** GiST overlap check ≈ O(log n) per insert per constraint.
**Failure scenarios:** adding the constraint to a table that already has overlaps fails the
migration (intended — fix data first); long transactions holding conflicting uncommitted rows
make other bookings wait.
**Debugging:** `\d appointments` in psql shows constraints; `SELECT conname FROM pg_constraint
WHERE contype='x'`; check `alembic current`; `/health` shows the revision.
**Scalability:** per-provider/patient contention only; GiST indexes grow with appointments —
archive/partition old years if needed.

---
## Feature 7 — Dashboard summary / analytics query templates (M2)
**What:** `GET /api/v1/dashboard/summary` → today's status counts, scheduled per day for 7 days,
30-day no-show and cancellation rates, 7-day utilization per provider.
**Business problem:** managers need capacity and leakage (no-shows) at a glance.
**Key code:** `analytics/service.py` — `status_counts` (GROUP BY), `daily_scheduled` (Python
`Counter` by date), `outcome_rates` (null-safe ratios), `provider_utilization` (capacity =
weekdays × clinic hours × 60), `dashboard_summary` (composition).
**Definitions matter in interviews:** no-show rate excludes cancelled and future visits
(denominator = completed + no_show); utilization counts scheduled + completed minutes.
**Complexity:** each query is one indexed range scan; Python bucketing O(rows in 7 days).
**Alternatives:** SQL `date_trunc` grouping, materialized views refreshed by a job, an OLAP
store at scale.
**Security:** aggregates only → all roles may read; this is also the *only* data surface the
M5 analytics agent will get.

---
## Feature 8 — Admin console: auth & data flow (M3) ⭐
**What:** Next.js app where staff log in, see the dashboard, find/register patients, filter
appointments and change status.
**Business problem:** operations staff need one fast, safe screen — not curl.

**Login flow:** `login/page.tsx` (Server Component reads `?next`/`?reason` inside Suspense) →
`login-form.tsx` (Client; `useActionState(login)`) → `actions/auth.ts#login` (Server Action):
POST FastAPI `/auth/login` via `apiFetch(auth:false)` → `setSession()` writes httpOnly cookie
(`maxAge` = token lifetime) → `redirect(safeNextPath(next))`. Wrong password: `ApiError(401)`
→ `{error: "Invalid email or password."}`, email echoed back, password never.

**Every page request:** `proxy.ts` (cookie present? else 307 to `/login?next=…`) → layout
prerendered shell → Suspense child calls `apiFetch` → reads cookie → `Authorization: Bearer` →
FastAPI. 401 → `redirect('/login?reason=expired')`; other errors → `ApiError` → `error.tsx`.

**Key code:** `lib/api/client.ts` (`apiFetch`: query building, `cache: "no-store"`, 503 on
network failure, FastAPI `detail` → message), `lib/dal.ts` (`cache(getCurrentUser)` —
one `/auth/me` per render no matter how many components ask), `lib/session.ts`.
**Alternatives:** NextAuth/Auth.js (more features, more abstraction), client-side SPA with
token in memory + refresh cookie.
**Failure scenarios:** API down → 503 message in error boundary; token expired mid-session →
redirect to login with notice; stale cookie on `/login` → no loop because proxy never
redirects *away* from `/login`.

---
## Feature 9 — Booking flow & stale-slot handling (M3) ⭐
**What:** `/appointments/new`: (1) clinician + day + length (GET form) → (2) patient search →
select (links) → (3) server-rendered free slots → `BookingForm` posts `bookAppointment`.
**Key code:** `appointments/new/page.tsx` (`Promise.all` of providers, patient, matches,
availability — parallel, not waterfall), `booking-form.tsx` (radio grid styled with
`has-checked:`; hidden inputs carry provider/patient/duration), `actions/appointments.ts`.
**The interesting path:** two staff load the same free slot; B books first; A submits →
FastAPI 409 → action calls `refresh()` (re-renders availability) and returns the error → A
sees the message *and* a slot list without the taken time. Verified in the browser (13 → 12 slots).
**Why URL state:** each step is a link/GET form → back button and bookmarks work, server
renders exactly what the URL says, no client state library.
**Status changes:** `status-actions.tsx` — one form, three submit buttons; the clicked
button's `name="status" value=…` is what the server receives.

---
## Feature 10 — Knowledge base: chunking, ingestion, vector search (M4) ⭐
**What:** turns `knowledge_base/*.md` into searchable, embedded passages in PostgreSQL.
**Business problem:** front-desk staff need policy answers instantly and consistently.
**Data flow:** `ingest_directory` → for each file: hash(chunker version + text) → skip if hash
and embedding model unchanged → `chunk_markdown` → `llm.embed(heading + text)` → dimension
check → replace chunks → one commit + `knowledge.reindexed` event. Removed files → delete
(cascade). `search` → PG: `ORDER BY embedding <=> CAST(:q AS vector) LIMIT k` filtered by
`embedding_model`; SQLite: Python cosine scan.
**Key code:** `core/vector.py` (`PgVector` UserDefinedType: list ↔ "[...]" text; `EmbeddingVector`
TypeDecorator picks vector vs JSON per dialect; registered in `ischema_names` for reflection),
`knowledge/chunking.py`, `knowledge/service.py`, migration `c41d7e9a2b55`.
**Complexity:** ingest O(total words) + one embedding call per document; search exact O(n·d)
on SQLite, ~O(log n) HNSW on PG.
**Failure scenarios:** embedding server down → 503; wrong dimension → clear error, nothing
written; switching models without re-ingest → search returns nothing (by design) instead of
garbage.
**Alternatives:** LangChain loaders/splitters, a vector DB, hybrid BM25 + vector with RRF.

---
## Feature 11 — Admin assistant: guarded, grounded, cited answers (M4) ⭐
**What:** `POST /assistant/ask` + `/assistant` page.
**Pipeline (`assistant/service.ask`):** `classify_question` (regex: emergency → clinical →
admin) → embed → `search(k=4)` → keep passages ≥ `min_score_for(llm)` → none? `no_answer`
(no model call) → `build_messages` (system rules + `<context>[1] heading\ntext…</context>`) →
`llm.complete(temperature=0)` → `extract_citations` (strip `[n]` outside 1..k) →
`answer_looks_clinical` → NOT_FOUND sentinel → response + audit (metadata only).
**Why this shape:** cheapest checks first (regex 0 ms, retrieval ~ms, LLM 10–30 s); each
stage independently testable with `SpyLLM`.
**Observed quality:** Ollama hit@1 0.95; answers grounded with citations; one paraphrase
slip; 7.5–33 s latency. Mock: instant, lexical, sometimes picks the wrong passage.
**Debugging:** response carries `retrieval_top_score`, `min_score`, sources with scores and
`cited` flags — enough to tell "retrieval failed" from "generation failed".
**Scalability:** generation dominates; options: streaming responses, smaller/faster or hosted
models, caching answers to frequent questions, a job queue for heavy load.

---
## Feature 12 — Operations agent: LangGraph supervisor + specialists (M5) ⭐
**What:** `POST /agents/chat` + `/agent` page. One message box for availability, bookings,
metrics and policy questions.
**Graph (`agents/graph.py`):** `guard` (M4 guardrail) → `route` (`route_by_rules`, else
`ask_structured(RouteChoice)`, else default knowledge) → `scheduling` | `analytics` |
`knowledge` | `unsupported`. Each node returns `{outcome?, trace: [step]}`.
**Scheduling agent (`scheduling_agent.run`):** `extract_request` (rules, then one LLM call for
missing fields) → `resolve_clinicians` (exact tokens ⊆ name → specialty alias → difflib
surname, cutoff 0.6) → day (default next weekday for availability; ask for bookings) →
`scheduling.availability` → `resolve_patients` (MRN or all name tokens) → `slot_problem`
(dry run) → `AgentProposal` or clarification with canonical one-click option messages.
**Analytics agent:** `choose_by_rules` → else `ask_structured(MetricChoice)` (enum) → one of
the vetted functions → reply + `DataTable`.
**Complexity:** rules O(message length); clinician resolution O(#providers); patient lookup
one indexed query (`ilike`) + filter.
**Failure scenarios:** ambiguous names → options; unknown clinician → list; weekend → next
Monday option; LLM down/invalid → rules-only behaviour (never an exception to the user).
**Alternatives:** ReAct tool-calling agent (fewer lines, less predictable), intent classifier
model, form-only UI (no NLU).

---
## Feature 13 — Human confirmation of agent proposals (M5) ⭐
**Code:** `agents/service.confirm_proposal`: role check → `_lock_own_proposal` (FOR UPDATE;
someone else's → 404) → status pending? (409) → expired? (mark expired, 422) →
`book_appointment(commit=False)` → on `DomainError`: rollback, mark `failed` with reason,
re-raise → else mark `confirmed`, link appointment, publish event, commit.
**Why `commit=False`:** the booking and the proposal update succeed or fail together.
**Tested races:** slot booked manually between proposal and confirm → 409 + `failed`; two
confirms at the same instant → one booking, status `confirmed`.

## Feature 14 — Transactional outbox + worker (M6) ⭐
- **Write side** `automation/outbox.py::enqueue` is an event-bus handler: it adds an
  `OutboxEvent` in the *publisher's* session, so `db.commit()` in the service commits the
  change, the audit row and the event together.
- **Claim** `worker.py::_claim`: `status='pending' AND next_attempt_at <= now`, oldest first,
  `LIMIT 1 FOR UPDATE SKIP LOCKED`.
- **Handle** `rules.py::handle_event` runs every rule subscribed to the event name; rules
  re-read current state (a document approved meanwhile → nothing to do) and call
  `create_task_once` with a business key.
- **Finish** success: `attempts+1, status=done, processed_at` and commit with the rule's writes.
  Failure: rollback, then `_record_failure` in a new session re-locks the row, counts the
  attempt, schedules `now + backoff(attempts)` or sets `failed` at 5.
- **Entry points**: `python -m app.worker` (loop, SIGTERM-safe), admin `POST /automation/run`.
- **Tests**: `tests/test_automation.py` (rollback, duplicates, backoff, failed + retry,
  4-worker race, UNIQUE backstop race).

## Feature 15 — Document intelligence and review (M6) ⭐
- `documents/extraction.py`: `INJECTION` tripwire → `classify_by_rules` (keyword scores, tie =
  unknown) → `extract_by_rules` (labelled lines) → one `ask_structured(DocumentFields)` for
  gaps → `normalise` per field → `grounded` check for model values.
- `documents/service.py`: `upload` (SHA-256 dedupe, CountingLLM, match, assess, publish,
  commit), `match_patient`, `assess` (checklist), `approve` (lock, re-validate, apply contact
  change via `update_patient(commit=False)`, publish, commit), `reject`.
- Frontend: `app/(console)/documents/page.tsx` (tabs, upload with samples),
  `[id]/page.tsx` (text, reasons, fields, match), `review-form.tsx` (type, patient by
  candidate or MRN, field corrections - only changed fields are sent), `actions/documents.ts`.
- Eval: `scripts/eval_documents.py` + `evals/document_eval.json` (rules only vs rules + model).

## Feature 16 — Hardening and deployment (M7)
- `core/middleware.py` (request id, route-template access log, security headers),
  `core/ratelimit.py` + `deps.ai_rate_limit` + login limit, `/health/live|ready` in `main.py`,
  `llm/openai_compat.py`, `frontend/next.config.ts` (CSP, standalone), Dockerfiles,
  `docker-compose.yml`, `scripts/backup.sh`, `scripts/restore-drill.sh`, `frontend/e2e/`.
