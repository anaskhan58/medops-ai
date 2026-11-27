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
