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

## Milestone 2

### 12. Docker & Compose ⭐
- **Image** = read-only template (layers); **container** = running instance of an image.
- **Volume** = data that outlives the container (`medops-pgdata`); `down -v` deletes it.
- **Port publishing** `127.0.0.1:5433:5432` = host-ip:host-port:container-port.
- **Healthcheck** (`pg_isready`) → "started" ≠ "ready to accept connections".
- `/docker-entrypoint-initdb.d` scripts run **only on first start of an empty volume**.
- **In code:** `docker-compose.yml`, `docker/postgres/init/`. **Self-check:** you edited the
  init SQL but nothing changed — why?

### 13. Database migrations ⭐
- A migration = versioned, ordered, reversible schema change (`upgrade`/`downgrade`), tracked
  in `alembic_version`. Autogenerate diffs models vs DB — always **review** the output.
- Expand/contract for zero-downtime: add nullable → backfill → enforce → remove old.
- Why not `create_all`: can't alter, no history, races across instances.
- **In code:** `backend/migrations/`, `tests/test_migrations.py`.
  **Self-check:** how do you add a NOT NULL column to a table with 1M rows safely?

### 14. Concurrency control in PostgreSQL ⭐
- Default isolation **READ COMMITTED**: each statement sees data committed before *it*
  started → check-then-insert races (both see "free").
- Fixes: **pessimistic** (`SELECT ... FOR UPDATE` row lock), **constraint** (unique /
  exclusion — the DB arbitrates), **SERIALIZABLE** + retry, **optimistic** (version column).
- **Exclusion constraint** = generalised UNIQUE: "no two rows where *these operators* all
  return true". Needs a GiST index; `btree_gist` adds `=` support for scalars like uuid.
- Range types: `tsrange(a, b, '[)')`; `&&` = overlaps.
- A conflicting insert **waits** for the other uncommitted transaction, then errors if it commits.
- **Self-check:** why couldn't the provider row lock stop the same patient being booked with two
  providers at once? (Answer measured in PROGRESS.md.)

### 15. Connection handling
- Pooling (`pool_size`, `max_overflow`), `pool_pre_ping` (detect dead connections),
  **connect timeouts** (fail fast). IPv4 vs IPv6 resolution of `localhost`.

### 16. Aggregation SQL
- `GROUP BY` + `COUNT`, filtered windows `[start, end)`, division-by-zero handling (return
  `null`, not 0 or a crash), Python vs SQL bucketing trade-off.

### 17. Testing concurrency
- `threading.Barrier` to line threads up; one session/connection per thread; assert on the
  *distribution* of outcomes; **negative control** to prove the test can fail.

## Milestone 3

### 18. React essentials ⭐
- Components = functions of props → UI. State (`useState`), effects (`useEffect`), keys in
  lists, controlled vs uncontrolled inputs (`defaultValue`).
- React 19 **actions**: `<form action={fn}>`; `useActionState(action, initial)` →
  `[state, formAction, pending]` for inline errors and disabled buttons without extra libraries.
- **In code:** `login-form.tsx`, `booking-form.tsx`, `status-actions.tsx`.

### 19. Next.js App Router (v16) ⭐
- **Server Components** (default): run on the server, can be `async`, can read cookies/API,
  ship zero JS. **Client Components** (`"use client"`): interactivity, hooks, run in browser.
- **Server Actions** (`"use server"`): functions the browser can call via forms; run on the
  server; here they are the only mutation path.
- `searchParams`/`cookies()` are **async** (Promises) in v15+.
- **Proxy** (`proxy.ts`, formerly Middleware): runs before every request; keep it cheap.
- Route groups `(console)` share a layout without affecting the URL.
- `error.tsx` boundaries get `{ error, retry }` in v16.
- **Self-check:** why is `UserMenu` a Server Component but `NavLinks` a Client Component?

### 20. Rendering & caching: Cache Components / Partial Prerendering ⭐
- Static shell prerendered at build; runtime data streams in via `<Suspense>`.
- Runtime data = cookies, headers, searchParams, uncached fetches, `new Date()`/`Math.random()`.
- `await connection()` = "from here on, request time only".
- `"use cache"` caches results — deliberately **not** used for patient data.
- **Self-check:** what would go wrong if `new Date()` ran during prerendering? (the "today"
  baked into the shell at build time)

### 21. Web auth & browser security ⭐
- Token storage: `localStorage` (readable by any injected script) vs `httpOnly` cookie
  (invisible to JS). Cookie flags: `HttpOnly`, `Secure`, `SameSite=Lax|Strict|None`, `Max-Age`.
- **XSS** (attacker runs JS in your page) vs **CSRF** (attacker's site makes your browser send a
  request with your cookies). SameSite + same-origin checks defeat classic CSRF.
- **Open redirect**: `?next=https://evil` after login → phishing. Validate to same-site paths.
- **BFF pattern**: the web server holds the session and calls APIs on the user's behalf.

### 22. Type-safe API contracts
- OpenAPI = machine-readable API description (FastAPI generates it from Pydantic).
- Codegen (`openapi-typescript`) → TS types; CI regenerate-and-diff catches drift.
- Alternatives: tRPC, GraphQL codegen, hand-written types (drift risk).

### 23. Numbers in UIs
- Floating point (0.1095 is stored as 0.10949999…), `toFixed` behaviour, **double rounding**.
  Rule: keep full precision until the final display step.

### 24. Frontend testing
- Unit (pure functions), component (render + query DOM like a user), E2E (real browser).
- Testing Library principle: query by visible text/role, not implementation details.

## Milestone 4

### 25. Embeddings & similarity ⭐
- An embedding maps text to a vector so that similar meaning → nearby vectors.
- **Cosine similarity** = dot(a,b)/(|a||b|) ∈ [-1, 1]; pgvector's `<=>` returns cosine
  **distance** = 1 − similarity. Normalised vectors: cosine = dot product.
- Scores from different models are on different scales (our answerable minimum: mock 0.204
  vs nomic 0.668) → thresholds are per model; never compare vectors across models.
- Lexical (bag-of-words/hashing) vs semantic embeddings: the mock only matches shared words.
- **Self-check:** why did "Can I pay my bill in instalments?" fail with the mock but work with nomic?

### 26. RAG pipeline ⭐
- Retrieve relevant passages → put them in the prompt → generate an answer grounded in them.
- Our stages: guard → embed → top-k → threshold → prompt → generate → verify → audit.
- Why RAG instead of fine-tuning: facts change (re-index in seconds), citations, no training,
  works with small local models.
- Failure modes: retrieval miss (wrong chunk), irrelevant context passed anyway, model
  ignores/misparaphrases context, prompt injection inside documents.

### 27. Chunking
- Trade-off: small chunks = precise retrieval, little context; large = more context, diluted
  embeddings. Strategies: fixed-size + overlap, recursive by separators, structure-aware
  (ours: markdown sections), semantic.
- Contextual headers ("Document — Section") help short chunks.

### 28. Vector indexes (ANN) ⭐
- Exact search = compare with every vector, O(n·d). ANN trades a little recall for speed.
- **HNSW**: multi-layer proximity graph; great recall/speed, more memory, slower builds.
  **IVFFlat**: k-means lists, probe a few; needs training data, cheaper memory.
- Planner may ignore the index on tiny tables (seen: 42 rows → seq scan — correct).
- Filters + ANN: filtering after the index scan can return < k rows (pgvector 0.8 iterative scans).

### 29. Retrieval evaluation ⭐
- **hit@k**: is the right item in the top k? **MRR**: mean of 1/rank of the right item.
- Calibrating a threshold: compare score distributions of answerable vs unanswerable
  questions; choose by the cost of each error (we chose recall-first).
- Know your eval's blind spots (ours is document-level, small, single-author).

### 30. LLM safety in practice
- Input guardrails (refuse before the model), output guardrails (block bad answers),
  grounding instructions, citation verification, no sensitive data in logs.
- Prompt injection: instructions hidden in retrieved text; defend by treating context as
  data, limiting who can add documents, and never letting the model take privileged actions.

## Milestone 5

### 31. What an "agent" is (and isn't) ⭐
- Agent = a component that decides what to do next (route, ask, call a function) based on
  input and state. "Multi-agent" here = a supervisor routing to specialists with narrow tools.
- Autonomy is a dial: ours proposes, a human disposes. Fully autonomous tool loops (ReAct) are
  powerful but harder to test, slower, and riskier with small models.

### 32. LangGraph basics ⭐
- `StateGraph(State)` → `add_node(name, fn)` → `add_edge` / `add_conditional_edges` →
  `compile()` → `invoke(state, context=...)`.
- State = TypedDict; nodes return partial updates; **reducers** (e.g. `operator.add`) merge
  list fields instead of overwriting.
- `Runtime[Context]` injects run-scoped dependencies (DB session, user) without putting them in
  state. Checkpointers persist state for pause/resume (`interrupt`); we didn't need one.
- **Self-check:** why is the DB session in context and not in state?

### 33. Structured output vs tool calling ⭐
- Tool calling: the model emits a function name + arguments; quality varies a lot by model.
- Structured output: decoding constrained by a JSON schema (grammar) → always parseable JSON.
  Still validate (Pydantic), and make fields **required-but-nullable** or keys may be omitted.
- Extract *phrases*, compute *values* in code.

### 34. Human-in-the-loop & idempotency
- Proposal → confirm/reject; expiry; ownership; idempotent confirm (second call = 409).
- Row lock (`SELECT … FOR UPDATE`) to serialise concurrent decisions; single transaction for
  "book + mark confirmed".

### 35. Hybrid NLU
- Regex/keyword rules for high-precision cases; LLM for recall on messy text; measure both.
- Know classic parsing traps: pattern order ("half an hour"), ambiguous dates (07/12), bare
  hours ("at 3"), fuzzy matching thresholds (difflib ratio = 2·matches / total length).

### 36. Evaluating agents
- Separate metrics per stage: routing accuracy, field extraction accuracy, end-to-end outcome.
- Report model calls and latency per request — they're the cost model of an LLM system.
- Never put eval items into prompts (that's training on the test set).

## Coming next (study ahead)
- **M6:** agents = LLM + tools + loop; LangGraph state graphs, supervisor pattern, tool
  calling, human-in-the-loop, guardrails.
- **M6:** structured extraction, schema validation of LLM output, retries, workflow engines.
