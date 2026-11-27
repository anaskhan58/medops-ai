# Counter-questions — defending each decision

Format: **Decision** → likely pushback → defensible answer. Concede real weaknesses; never bluff.

## Modular monolith
> "Microservices are industry standard — why a monolith?"

At this scale microservices add network failures, distributed transactions and deployment
overhead with no benefit. A booking writes an appointment and its audit row atomically — in
microservices that needs a saga or outbox. Module boundaries (router/service/model per domain,
services as the only entry point) keep the option to extract later. First candidate: document
processing, because it's CPU-heavy and async.

> "Then aren't the boundaries fake? `Appointment` has an FK to `patients`."

Partly fair. It's a shared-database monolith; the FK buys referential integrity that a split
would lose. If we extracted scheduling we'd replace the FK with a patient id + an event-fed
local copy. I chose integrity now over hypothetical independence.

## SQLite in tests
> "Your tests use SQLite but production is Postgres. Aren't they lying?"

Not any more for the parts that matter: since M2 the full suite (48 tests) runs on PostgreSQL,
including migrations, exclusion constraints and concurrency tests. SQLite is kept only as the
fast default; the 4 Postgres-only tests are skipped there with an explicit reason.

## Exclusion constraints + row lock (M2 — now implemented and measured)
> "If you have the constraint, why keep the lock and the service check?"

The constraint is the guarantee; the service check gives the user a clear message in the
common, non-racing case, and the lock keeps same-provider races from even reaching the
constraint (fewer aborted transactions). I measured each layer: lock alone held the provider
race 15/15; without the patient constraint, 5 concurrent bookings all succeeded 15/15.

> "Isn't catching IntegrityError and returning 409 hiding errors?"

Only for the two named overlap constraints — I read the constraint name from the driver
diagnostics and re-raise anything else, so an FK or NOT NULL violation still surfaces as a 500.

> "Exclusion constraints tie you to PostgreSQL."

Yes, deliberately. The migration is dialect-guarded so SQLite still works for quick tests, but
production correctness relies on Postgres. Portability isn't worth giving up a database-level
invariant in a healthcare scheduling system.

## Alembic / migrations
> "Why not let the app create tables on startup? It's simpler."

It can't alter existing tables, gives no history or rollback, and with several instances the
startup DDL races. Migrations are a reviewed, ordered release step; a test fails if the models
and migrations ever disagree.

## SQLite AND Postgres in tests
> "Two databases double your maintenance."

The default run on SQLite takes ~37 s with no Docker — good for the inner loop. The Postgres run
is the source of truth and runs in CI. Only 4 tests are Postgres-specific and are skipped
explicitly with a reason. If divergence ever costs more than it saves, I'd drop SQLite.

## Dashboard queries
> "Why not let users (or an LLM) write SQL for analytics?"

Free-form SQL from an LLM is a data-exfiltration and correctness risk. Fixed, parameterised
functions are testable, PHI-free and RBAC-checked. The cost is flexibility — a new question
needs a new function, which I accept for an MVP in healthcare.

## Backend-for-frontend (M3)
> "Isn't proxying every call through Next.js an extra hop and a bottleneck?"

Yes, one extra server-to-server hop on the same network. In exchange the token never reaches
browser JavaScript, there's no CORS configuration, and the API's address and raw errors stay
private. For an admin console with tens of users that's clearly worth it; at large scale the
Next.js tier scales horizontally like any stateless service.

> "Why not just put the JWT in localStorage like many tutorials?"

Any script running in the page — an XSS bug or a compromised dependency — can read
localStorage and send the token anywhere, and it stays valid until expiry. An httpOnly cookie
can't be read by scripts. XSS is still serious (the attacker can act while the page is open),
but they can't steal a reusable credential.

> "Your proxy only checks the cookie exists. Isn't that insecure?"

It's intentionally optimistic — it runs on every request and prefetch, so it must be cheap.
Real checks happen at FastAPI on every call; an invalid token gets 401 and the user is sent to
login. The Next.js docs recommend exactly this split.

## Cache Components
> "You added complexity (Suspense everywhere) for an internal tool."

It's the framework default and becomes mandatory in the next major version, so fighting it
would be the bigger cost. The benefit is real: the shell and navigation render instantly while
data streams. The discipline is simple to state (runtime data inside Suspense, no caching of
patient data) and the build/dev server flags violations — it caught one for me.

## No component library
> "Why hand-roll UI instead of shadcn/MUI?"

The console needs ~10 primitives (button, input, card, table, badge, alert). Writing them in
Tailwind took less time than learning a library's API and adds no dependencies to audit. If the
UI grew (modals, comboboxes, date pickers with accessibility), I'd adopt Radix/shadcn rather
than reimplement accessible widgets.

## Manual browser testing
> "So your UI isn't really tested?"

Pure logic and components have 24 automated tests; the build enforces rendering rules; the
API contract is checked in CI. Full flows were verified manually in a real browser, including
the stale-slot conflict. I'm explicit that automated E2E (Playwright) is still missing.

## RAG design (M4)
> "Why not LangChain / LlamaIndex?"

The pipeline is about 300 lines and every step — guardrail, retrieval filter, threshold,
prompt, citation check — is visible and unit-tested with a spy model. Frameworks speed up
prototypes but hide prompts and control flow, which matters in a healthcare setting where I
need to explain exactly why the assistant answered or refused. I'd adopt one if I needed many
connectors or complex retrieval strategies.

> "Regex guardrails? That's naive."

They're the first layer, not the only one: deterministic, instant, testable (19/19 on the
set), and they guarantee refused questions never reach a model. I know they miss paraphrases
and can over-refuse. The next layer is a classifier or LLM judge; the output guardrail
already catches dosage-like answers that slip through.

> "Your eval has 22 questions. That's not evidence."

Agreed — it's a regression check and calibration tool, not a benchmark, and I say so in the
docs. It still caught real things: the threshold overlap, and (by inspection) a
document-level false positive. With real usage logs I'd build a larger labelled set.

> "Why a separate threshold per provider? Seems hacky."

Cosine scores aren't comparable across embedding models — our answerable minimum was 0.204
with the mock and 0.668 with nomic. A single number would be wrong for at least one of them.
Each value comes from a measured sweep and is documented with the data.

> "pgvector won't scale like a real vector database."

At thousands or even low millions of vectors with HNSW it's fine, and it gives transactions,
joins and one system to run. If retrieval traffic or vector count grew by orders of magnitude,
I'd move vectors to a dedicated store behind the same `search()` interface.

> "llama3.2 made a mistake in an answer. Why ship it?"

It's the local default for a demo on a laptop, and I documented the slip. Citations let staff
verify every answer against the source text, which the UI shows. For real use I'd evaluate a
larger model and add faithfulness checks before trusting it unsupervised.

## Agents (M5)
> "That's mostly regex with an LLM sprinkled on top. Is it really an agent system?"

It's a deliberate hybrid. Rules handle the clear cases with zero model calls in milliseconds;
the LLM handles the long tail — I measured it lifting patient extraction from 3/6 to 6/6.
LangGraph orchestrates a supervisor and three specialists with clear boundaries. Calling a
3B model for every step would make each request 20+ seconds and less predictable, for no gain
on the cases rules already get right.

> "Why not let the agent call the booking tool directly?"

Because a wrong booking in a clinic has real cost and small models make mistakes. The agent
prepares a proposal with a plain-language summary; a person confirms; the same booking service
as the UI runs with all locks and constraints. Autonomy can be increased later for low-risk
actions with evidence from logs.

> "Why not use LangGraph's built-in interrupt for human approval?"

That needs a checkpointer to persist and resume the graph. Here, resuming means "call the
booking service", so a proposals table is simpler, survives restarts, is queryable for audit,
and doesn't tie the business process to the agent framework.

> "Your LLM router got 25/27 — worse than you'd hope."

Yes, and both prompt variants are documented with their misses. Rules route the meaningful
requests; the model is only asked when rules aren't sure, and every misroute is harmless because
nothing changes without confirmation. A trained classifier or a larger model is the upgrade.

> "Fuzzy matching at 0.6 could pick the wrong doctor."

It could suggest one — but the full name is in the proposal the human confirms, and multiple
close matches produce a question rather than a guess.

## Row lock vs exclusion constraint (original M1 answer)
> "Why lock the provider row instead of a DB constraint?"

The lock is portable and readable; the exclusion constraint is stronger (it also catches
writes that bypass the service, and patient-side races if added for patients too). I plan both:
the constraint as the guarantee, the service check for a friendly 409 message.

> "Doesn't locking hurt throughput?"

Only bookings for the *same* provider serialise, and that's the resource that actually conflicts.
A provider has at most dozens of bookings a day; contention is negligible. Different providers
never block each other.

## JWT
> "Stateless JWTs can't be revoked — why use them?"

Correct. Mitigations today: short expiry (60 min), and we reload the user on every request, so
deactivating an account takes effect immediately even with a valid token. Missing: refresh
token rotation and a denylist; I'd add those before real users. Sessions would also be fine
here — the choice is mostly about not needing a shared session store.

> "HS256 — why not RS256?"

Only one service issues and verifies tokens, so a shared secret is simpler. RS256 matters when
other services must verify without being able to mint tokens.

## Synchronous event bus
> "Isn't running handlers in the request a scalability problem?"

Yes, if handlers get slow. Today the only handler inserts one row in the same transaction, which
is the cheapest way to guarantee every change is audited. For automations (M6) that may call an
LLM, I'll use a transactional outbox + worker: events are committed atomically with the change
and delivered at-least-once to idempotent handlers.

## UUID primary keys
> "UUIDs are bigger and fragment indexes."

True: 16 vs 8 bytes and random insert positions. At our scale that's irrelevant; the benefit is
non-enumerable ids in URLs of a healthcare app. UUIDv7 (time-ordered) would remove most of the
fragmentation if it mattered.

## Mock LLM
> "A mock LLM tests nothing real."

It tests everything *around* the model: prompt assembly, tool routing, retrieval ranking with
known vectors, guardrails, error handling — deterministically and for free in CI. Model
quality is evaluated separately with an eval set against a real model (Ollama locally), and I
report those numbers only once measured.

## Redis not used
> "Why no Redis — every stack has it?"

Every dependency is operational cost. Nothing yet needs shared cross-process state. Concrete
triggers to add it: rate limiting across multiple instances, a token denylist, or a job queue
if the DB-backed outbox becomes a bottleneck.

## Outbox and worker (M6) - CTO counter-questions
- **"Why not Kafka?"** Because the requirement is "never lose an automation trigger that
  belongs to a committed change", which needs the outbox *anyway*. Kafka would be a second
  system behind the outbox. At clinic scale the table is the queue; I'd add a broker when there
  are many independent consumers or cross-service events.
- **"Polling is wasteful."** Two seconds of idle polling on an indexed query is cheap; it is
  measurable and replaceable by `LISTEN/NOTIFY` as a wake-up signal (keeping the table as the
  source of truth).
- **"So it's exactly-once?"** No. Delivery is at-least-once; the *effects* are effectively-once
  because of idempotency keys + UNIQUE. For external effects (email, webhooks) the receiver
  must dedupe.
- **"What if a rule has a bug and fails forever?"** Five attempts with backoff, then `failed`
  with the error visible to admins; fix and Retry. Other events are not blocked (one event per
  transaction, ordered by creation but skipped if locked).
- **"Two workers process the same event?"** `SKIP LOCKED` prevents it while a row is held;
  tested with 4 workers × 40 events (attempts = 1 for all).

## Document intelligence (M6)
- **"Why not let the LLM do all the extraction?"** Labelled documents: rules got 35/35 fields
  with 0 calls. The model costs ~13 s per prose document locally and widens the injection
  surface. Rules first, model for gaps, code validates both.
- **"Your confidence score is made up."** It isn't presented as a score: it's a checklist with
  reasons, labelled as not a probability, and it never auto-approves. Calibration needs
  labelled outcomes I don't have.
- **"The injection detector can be bypassed."** Yes, it's a tripwire. The layers that don't
  depend on it: grounding, schema + validation, human approval. The eval showed the attack
  working before those fixes.
- **"Why should I trust 55/59?"** Don't over-trust it: 13 synthetic documents, single author,
  and I fixed bugs after seeing it. It is a regression check, not a benchmark.

## Hardening (M7)
- **"In-memory rate limiting doesn't work with replicas."** Correct and documented; one API
  process today. Shared counters (Redis) are the trigger for introducing Redis.
- **"Why disable Swagger in production?"** It's an unauthenticated map of the API; the schema
  is still exported at build time for type generation.
- **"Is this production-ready?"** No. It is a locally verified deployment: no TLS, single
  instance, no alerting, no compliance review. The docs list exactly what's missing.
