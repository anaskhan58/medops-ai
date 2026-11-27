# Foundations — study in parallel with development

Each topic: the 20% that matters for this code, where it appears, and a self-check.
Study order follows the milestones. ⭐ = asked in almost every backend interview.

## Milestone 1

### 1. HTTP & REST ⭐
- Verbs: GET (safe, idempotent), POST (create, not idempotent), PATCH (partial update),
  PUT (full replace, idempotent), DELETE.
- Status codes used here: 200, 201 Created, 401 (who are you?), 403 (I know you, not allowed),
  404, 409 Conflict (state clash), 422 Unprocessable (valid JSON, invalid content).
- Resource naming: nouns (`/appointments`), sub-resource actions as state changes
  (`PATCH /appointments/{id}/status`) instead of verbs (`/cancelAppointment`).
- **In code:** every `router.py`. **Self-check:** why is double-booking 409 and not 400?

### 2. FastAPI & dependency injection ⭐
- A route's parameters are resolved by FastAPI: path/query/body from the request, and
  `Depends(...)` from functions. Dependencies can depend on others (`require_roles` →
  `get_current_user` → `get_db`).
- `Annotated[User, Depends(...)]` aliases (`CurrentUser`, `AdminUser`) keep signatures short.
- Generator dependencies (`yield`) give setup/teardown — `get_db` always closes the session.
- **In code:** `core/deps.py`. **Self-check:** how would you override `get_db` in a test?

### 3. Pydantic validation
- Models declare types + constraints (`Field(min_length=..)`, `AwareDatetime`, `EmailStr`).
- `from_attributes=True` lets a response model read an ORM object.
- Response models are a security boundary: fields not declared are never returned.
- **Self-check:** where does a request with `duration_minutes: 500` get rejected?

### 4. SQL & relational modelling ⭐
- Primary/foreign keys, unique constraints, CHECK constraints, `ON DELETE RESTRICT`.
- Composite index `(provider_id, start_at)`: B-tree sorted by provider then time → equality on
  the first column, range on the second. Order matters (leftmost-prefix rule).
- Transactions & ACID; **isolation levels** (Read Committed default in Postgres) and why
  check-then-insert races happen under it.
- Row locks `SELECT ... FOR UPDATE`.
- **Self-check:** would an index on `(start_at, provider_id)` serve the overlap query as well?

### 5. SQLAlchemy 2.0 ORM
- `DeclarativeBase`, `Mapped[...]`, `mapped_column`. Session = unit of work: `add` →
  `flush` (SQL sent, ids assigned, not committed) → `commit`.
- Loading strategies: lazy (N+1 risk), `selectinload` (one extra query per relationship).
  Here relationships are `lazy="raise"` so accidental N+1 fails loudly.
- `TypeDecorator` for custom column behaviour (`UTCDateTime`).
- **Self-check:** why call `db.flush()` before publishing an event?

### 6. Authentication & authorization ⭐
- Hashing vs encryption; why bcrypt (slow, salted, adaptive cost) vs SHA-256 (fast → brute-forceable).
- JWT = `base64(header).base64(payload).signature`. Signed, **not encrypted** — never put
  secrets in it. HS256 (shared secret) vs RS256 (private sign / public verify).
- Attacks: `alg=none`, algorithm confusion, token theft, user enumeration.
- RBAC vs ABAC (attribute-based: "providers may only see *their* appointments").
- **Self-check:** how would you log a user out with stateless JWTs?

### 7. Interval scheduling (algorithms) ⭐
- Half-open intervals `[s, e)`; overlap iff `s1 < e2 and s2 < e1`.
- Availability = sweep line over two sorted lists: O(S + A).
- Related LeetCode: Meeting Rooms I/II (252/253), Merge Intervals (56), Insert Interval (57),
  My Calendar I (729).
- **Self-check:** how would you find the earliest slot shared by a patient and any of 3 providers?

### 8. Finite state machines
- Appointment statuses + `ALLOWED_TRANSITIONS` dict = explicit FSM; illegal transitions → 422.
- **Self-check:** add "checked_in" between scheduled and completed — what changes?

### 9. Event-driven design
- Pub/sub decouples "something happened" from "what reacts". Sync in-process vs async broker.
- Transactional outbox pattern, at-least-once delivery, idempotent consumers.
- **Self-check:** what happens today if the audit handler throws?

### 10. Design patterns used
Strategy (`LLMProvider`), Factory (`get_llm_provider`, `create_app`), Dependency Injection,
Repository-ish service layer, Observer (event bus), State machine.

### 11. Testing
pytest fixtures (scope, autouse, `yield` teardown), parametrize, test pyramid, test isolation,
why in-memory DB tests can lie (SQLite ≠ Postgres).

## Coming next (study ahead)
- **M2:** Docker (images vs containers, layers, volumes, networks), Compose, Alembic
  migrations, connection pooling, Postgres exclusion constraints + `btree_gist`.
- **M3:** React (state, effects, props), Next.js App Router (server vs client components),
  TypeScript basics, fetching + auth token storage (cookie vs localStorage trade-offs).
- **M4:** embeddings, cosine similarity, chunking strategies, ANN indexes (HNSW vs IVFFlat),
  RAG pipeline, hallucination + grounding, retrieval evaluation (hit@k, MRR).
- **M5:** agents = LLM + tools + loop; LangGraph state graphs, supervisor pattern, tool
  calling, human-in-the-loop, guardrails.
- **M6:** structured extraction, schema validation of LLM output, retries, workflow engines.
