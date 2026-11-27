# Architecture

## 0. System overview (as implemented, Milestone 7)
```mermaid
flowchart LR
    U[Staff browser] -- HTTPS in a real deployment;<br/>HTTP on localhost --> W
    subgraph Compose[docker compose - local deployment, ports bound to 127.0.0.1]
        W[web: Next.js 16 standalone<br/>BFF + Server Actions<br/>httpOnly JWT cookie, CSP]
        A[api: FastAPI modular monolith<br/>uvicorn, JSON logs, rate limits,<br/>/health/live + /health/ready]
        K[worker: python -m app.worker<br/>outbox delivery, SKIP LOCKED]
        M[migrate: one-shot<br/>alembic upgrade head<br/>+ demo seed]
        D[(db: PostgreSQL 17 + pgvector<br/>business tables, audit_logs,<br/>outbox_events, knowledge vectors)]
    end
    L[[Model server - optional<br/>mock in-process / Ollama on host /<br/>any OpenAI-compatible endpoint]]
    W -- server-side fetch, Bearer JWT --> A
    A -- SQLAlchemy 2 / psycopg 3 --> D
    K -- claim, handle, commit --> D
    M --> D
    A -. rules first; model only for gaps .-> L
```
The browser only ever talks to `web`. `web` holds the JWT in an httpOnly cookie and calls
`api` server-to-server. `api` and `worker` are the same image with different commands; the
worker shares no memory with the API - they coordinate only through PostgreSQL rows.

## 1. Style: modular monolith
One deployable FastAPI process, internally split into **domain modules** with explicit
boundaries. Each module owns its tables and exposes a service API; other modules call the
service, not the tables (one pragmatic exception today: `Appointment` has foreign keys to
`patients` and `users`, which is normal inside one database).

```
backend/app
├── core/                 cross-cutting, no business rules
│   ├── config.py         Settings (env vars, MEDOPS_ prefix, prod-secret guard)
│   ├── database.py       engine, SessionLocal, Base, get_db dependency
│   ├── types.py          UTCDateTime column type, utcnow()
│   ├── security.py       bcrypt hashing, JWT create/decode
│   ├── deps.py           CurrentUser, require_roles (RBAC), DbSession
│   ├── errors.py         DomainError → 404/409/422 (429 via ratelimit)
│   ├── events.py         DomainEvent, EventBus (in-process pub/sub)
│   ├── logging.py        JSON-lines formatter (API + worker)
│   ├── middleware.py     request id, access log (route templates only), security headers
│   └── ratelimit.py      in-process sliding-window limiter (login, AI endpoints)
├── modules/
│   ├── identity/         users, login, roles
│   ├── patients/         synthetic patient admin records
│   ├── scheduling/       providers, appointments, availability
│   ├── analytics/        read-only metric "query templates" + /dashboard/summary
│   ├── knowledge/        policy documents, chunking, embeddings, vector search
│   ├── assistant/        guardrails, grounded prompting, citations, evaluation
│   ├── agents/           LangGraph graph, rules NLU, scheduling/analytics agents, proposals
│   ├── documents/        intake: extraction (rules + LLM fallback), matching, review
│   ├── automation/       outbox, worker loop, rules → tasks, tasks + admin outbox API
│   └── audit/            audit log (event subscriber) + admin read API
├── llm/                  LLMProvider strategy: mock | ollama | openai-compatible
├── models.py             imports all models (metadata registry)
├── seed.py               synthetic dataset generator (needs a migrated schema)
├── worker.py             worker entry point (python -m app.worker [--once]), SIGTERM-safe
└── main.py               app factory: routers, middleware, error handler, health probes
backend/migrations/       Alembic: env.py + versions/ (schema is owned here, not by the app)
docker-compose.yml        db (+ migrate, api, worker, web for the full local stack)
```
Each module follows **router → service → model**:

| Layer | Responsibility | Must NOT |
|---|---|---|
| `router.py` | HTTP: parse, validate (Pydantic), authN/authZ via dependencies, serialise | contain business rules |
| `service.py` | business rules, transactions, publish events | know about HTTP (`HTTPException`) |
| `models.py` | SQLAlchemy tables, constraints, indexes | contain workflows |
| `schemas.py` | request/response contracts (Pydantic) | leak internal fields (e.g. password hash) |

## 2. Request flow — booking an appointment
```mermaid
sequenceDiagram
    participant C as Client
    participant R as scheduling.router
    participant D as deps (JWT + RBAC)
    participant S as scheduling.service
    participant DB as Database
    participant B as EventBus
    participant A as audit handler
    C->>R: POST /api/v1/appointments (Bearer JWT, JSON)
    R->>D: get_current_user + require_roles(admin, staff)
    D->>DB: SELECT user by id from token "sub"
    R->>S: book_appointment(data, actor)
    S->>S: validate future / weekday / clinic hours
    S->>DB: SELECT provider FOR UPDATE (row lock on Postgres)
    S->>DB: SELECT overlapping scheduled appt (provider OR patient)
    alt clash
        S-->>R: ConflictError → 409
    else free
        S->>DB: INSERT appointment (flush)
        Note over S,DB: exclusion constraints re-check;<br/>violation → rollback → same 409
        S->>B: publish appointment.booked
        B->>A: write_audit_log (same transaction)
        S->>DB: COMMIT (appointment + audit row atomically)
        R-->>C: 201 AppointmentOut
    end
```

## 3. Event-driven core: synchronous bus + transactional outbox (M6)
`EventBus.publish(db, event)` calls subscribers **synchronously inside the caller's
transaction**. Two subscribers matter:
- `audit.handlers` writes an `audit_logs` row (metadata only).
- `automation.outbox.enqueue` writes an `outbox_events` row for events a rule cares about.

Both rows commit or roll back **with the business change** - no change without its event, no
event without its change. The slow or failure-prone part (automation) runs later in the worker:

```mermaid
sequenceDiagram
    participant S as service (e.g. documents.approve)
    participant DB as PostgreSQL
    participant W1 as worker 1
    participant W2 as worker 2
    S->>DB: UPDATE documents + INSERT audit_logs + INSERT outbox_events
    S->>DB: COMMIT (one transaction)
    W1->>DB: SELECT ... WHERE status='pending' AND next_attempt_at<=now<br/>ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED
    W2->>DB: same query - skips the row W1 holds, takes the next one
    W1->>W1: rules.handle_event (idempotency key per business fact)
    alt handler succeeds
        W1->>DB: INSERT tasks ; UPDATE outbox SET status='done' ; COMMIT
    else handler raises
        W1->>DB: ROLLBACK (partial writes vanish)
        W1->>DB: new tx: re-lock row, attempts+1, retry at now + 5s x 2^(n-1) (cap 300 s)<br/>or status='failed' after 5 attempts
    end
```
**Semantics, stated precisely.** Delivery is *at-least-once*: a crash between handling and
committing leaves the row `pending`, so it is handled again; duplicate events can also exist.
Business effects are *effectively-once* because each rule derives an idempotency key from the
business fact (`referral_booking:<document id>`) and `tasks.idempotency_key` is UNIQUE - the
constraint is the backstop when two workers race past the application check. This is not
exactly-once delivery, and nothing here guarantees zero data loss: that depends on PostgreSQL
durability and backups (docs/RELIABILITY.md).

## 3b. Document intelligence (M6)
```mermaid
flowchart TD
    T[Plain-text synthetic document] --> H{SHA-256 seen before?}
    H -- yes --> X409[409 duplicate]
    H -- no --> I{Instruction-like text?<br/>injection tripwire}
    I -- yes --> NL[LLM disabled for this document<br/>indicator forced low]
    I -- no --> C
    NL --> C{classify by keyword rules}
    C -- tie / no signal --> CL[LLM DocTypeChoice<br/>JSON schema] --> F
    C -- clear --> F[labelled-line extraction per type]
    F -- required fields missing --> FL[ONE LLM call: DocumentFields<br/>fills only what rules missed]
    F --> N
    FL --> G[grounding: LLM value must occur in the text] --> N
    N[normalise + validate in code:<br/>ISO dates, ambiguous 03/02 refused, MRN, member id,<br/>specialty aliases, negation-aware urgency, email]
    N --> PM[patient match: mrn+dob / mrn / name+dob /<br/>conflict / ambiguous / none - never name only]
    PM --> AS[validation-based indicator high/medium/low + reasons<br/>NOT a calibrated probability]
    AS --> R[(documents: needs_review<br/>+ audit + outbox in one transaction)]
    R --> HR{Human review}
    HR -- approve --> AP[lock row, re-validate corrections,<br/>apply contact update to patient,<br/>status approved - one transaction]
    HR -- reject --> RJ[status rejected + note]
```
Every document waits for a person; nothing extracted is applied automatically.

## 4a. RAG admin assistant (implemented, M4)

```mermaid
flowchart TD
    Q[Question from console] --> G{Input guardrail<br/>regex rules}
    G -- emergency --> E[Emergency message<br/>no model call]
    G -- clinical --> C[Refusal<br/>no model call]
    G -- admin --> EMB[Embed question<br/>LLMProvider.embed]
    EMB --> S[(knowledge_chunks<br/>vector 768 + HNSW<br/>WHERE embedding_model = current)]
    S --> T{top score ≥ provider threshold?}
    T -- no --> N[No answer - nothing relevant]
    T -- yes --> P[Prompt: rules + numbered passages in context tags]
    P --> L[LLMProvider.complete<br/>mock extractive / llama3.2]
    L --> V[Verify: strip invalid citations,<br/>output guardrail, NOT_FOUND sentinel]
    V --> R[Answer + sources + scores]
    R --> A[(audit: status, grounded, top score —<br/>never the text)]
```

Ingestion (`scripts/ingest_knowledge.py` or admin `POST /knowledge/reindex`):
`*.md` → section chunker → `embed(heading + text)` → replace that document's chunks → one
transaction. Skips documents whose hash (text + chunker version) **and** embedding model are
unchanged; deletes documents whose files disappeared.

Key files: `app/core/vector.py`, `app/modules/knowledge/{chunking,service,models,router}.py`,
`app/modules/assistant/{guardrails,prompts,service,evaluation,router}.py`,
`app/llm/{base,mock,ollama,factory}.py`, `scripts/{ingest_knowledge,eval_rag}.py`.

## 4. Multi-agent operations agent (implemented, M5)
```mermaid
flowchart TD
    M[Staff message] --> G{guard<br/>clinical / emergency?}
    G -- yes --> X[Refusal · 0 model calls]
    G -- no --> R{route<br/>rules first}
    R -- unsure --> RL[LLM RouteChoice<br/>JSON schema] --> R2{intent}
    R -- sure --> R2
    R2 -- book / availability --> S[Scheduling agent]
    R2 -- analytics --> A[Analytics agent]
    R2 -- knowledge --> K[Knowledge agent = M4 RAG]
    R2 -- unsupported --> U[Capabilities message]
    S --> SX[rules parse → LLM fills missing phrases →<br/>code resolves clinician, patient, date, time]
    SX --> SC{slot_problem?}
    SC -- problem / ambiguity --> O[Clarification + one-click options]
    SC -- ok --> P[(agent_proposals: pending, 15 min)]
    P --> H[Human clicks Confirm]
    H --> B[confirm_proposal: lock row →<br/>book_appointment commit=False →<br/>proposal confirmed · one transaction]
    A --> F[Fixed metric functions<br/>status_counts, outcome_rates, utilization…]
```
Principles:
- **Deterministic first, LLM for the long tail, code validates everything.** Rules handle the
  clear cases in milliseconds; the LLM (JSON-schema constrained) only extracts raw phrases or
  picks from an enum; dates are parsed and entities resolved by code.
- **Agents never mutate business data.** The only write is a proposal row; a human confirms;
  the normal booking service runs with every rule, lock and DB constraint.
- **Same services as the UI**: availability, slot checks, booking, metrics and RAG are the
  existing functions — rules are enforced once.
- **Observable**: every response carries the route source, a per-node trace with timings,
  and the number of model calls; the audit log records the same metadata (no message text).

LangGraph usage: `StateGraph(AgentState, context_schema=AgentContext)`; nodes receive
`runtime: Runtime[AgentContext]` (DB session, counting LLM, user, clock); `trace` uses an
`operator.add` reducer; conditional edges after `guard` and `route`. No checkpointer is needed
because human-in-the-loop state lives in our own `agent_proposals` table (DD-028).

## 5. Infrastructure (M7)
Two ways to run, same code:
- **From source (development):** `docker compose up -d db`, then uvicorn (8000), the worker and
  `next dev` (3000) on the host.
- **Full local stack:** `docker compose up -d --build` → `db` (5433), `migrate` (one-shot),
  `api` (8001), `worker`, `web` (3001). Images run as non-root users; health checks use
  `/health/ready` (API) and `/login` (web). See docs/DEPLOYMENT.md.

Not present on purpose: Kubernetes, a message broker, Redis, a separate vector database. The
outbox table is the queue; PostgreSQL row locks coordinate workers; pgvector holds embeddings.
Each would be added only when a measured need appears (DESIGN_DECISIONS.md DD-011, DD-033).

## 6. Frontend: Next.js backend-for-frontend (M3)

```mermaid
sequenceDiagram
    participant B as Browser
    participant P as proxy.ts
    participant N as Next.js server (RSC + Server Actions)
    participant F as FastAPI
    B->>P: GET /appointments (cookie medops_session?)
    alt no cookie
        P-->>B: 307 /login?next=/appointments
    else cookie present (optimistic)
        P->>N: continue
        N-->>B: static shell (nav, headings, skeletons) immediately
        N->>F: GET /api/v1/appointments (Authorization: Bearer <JWT from httpOnly cookie>)
        F-->>N: JSON (RBAC enforced here)
        N-->>B: streamed table HTML replaces the skeleton
    end
    B->>N: Server Action bookAppointment(form)
    N->>F: POST /api/v1/appointments
    alt 201
        N-->>B: redirect /appointments?booked=<id>
    else 409
        N-->>B: {error} + refresh() → re-rendered availability
    end
```

**Key properties**
- **The browser never holds the JWT** and never calls FastAPI. XSS can't read the token
  (`httpOnly`); no CORS surface; the API address stays server-side.
- **Three layers of auth**: `proxy.ts` (cheap cookie-presence redirect) → `apiFetch`
  (401 → `/login?reason=expired`) → FastAPI RBAC (the real gate). UI role checks
  (`lib/roles.ts`) only hide buttons.
- **Static shell + streaming (Cache Components / PPR)**: page frames are prerendered at
  build; every per-user part (cookies, `searchParams`, API data, the clock) is inside
  `<Suspense>` and streams at request time. Build marks all console routes `◐`.
  Patient data is never `"use cache"`d (freshness + no cross-user sharing).
- **URL is the state**: search, filters, pagination and booking steps are query params,
  driven by plain `GET` forms and links (work without JS, shareable, back button works).
  Only mutations use Server Actions + `useActionState` for inline errors/pending state.
- **Contract**: `backend/scripts/export_openapi.py` → `frontend/openapi.json` →
  `openapi-typescript` → `src/lib/api/schema.d.ts`; CI fails if regeneration changes them.

```
frontend/src
├── proxy.ts                    optimistic auth redirect
├── lib/api/{client,errors,types,schema.d.ts}   server-only fetch gateway + generated types
├── lib/{session,dal}.ts        httpOnly cookie, cached current user (server-only)
├── lib/{format,dates,navigation,roles,constants}.ts   pure helpers (unit-tested)
├── components/                 presentational UI (no component library)
└── app/
    ├── login/                  public
    ├── actions/                Server Actions (auth, patients, appointments)
    └── (console)/              authenticated route group: layout, error.tsx, pages
```

## 7. Analytics as query templates
`modules/analytics/service.py` exposes fixed, parameterised functions (`status_counts`,
`daily_scheduled`, `outcome_rates`, `provider_utilization`). The dashboard calls them; the M5
analytics agent will only be able to call these (chosen by the LLM, arguments validated),
never write SQL. This is the main defence against prompt-injected data exfiltration.
