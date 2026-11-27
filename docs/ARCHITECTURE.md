# Architecture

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
│   ├── errors.py         DomainError → 404/409/422
│   └── events.py         DomainEvent, EventBus (in-process pub/sub)
├── modules/
│   ├── identity/         users, login, roles
│   ├── patients/         synthetic patient admin records
│   ├── scheduling/       providers, appointments, availability
│   ├── analytics/        read-only metric "query templates" + /dashboard/summary
│   ├── knowledge/        policy documents, chunking, embeddings, vector search
│   ├── assistant/        guardrails, grounded prompting, citations, evaluation
│   ├── agents/           LangGraph graph, rules NLU, scheduling/analytics agents, proposals
│   └── audit/            audit log (event subscriber) + admin read API
├── llm/                  LLMProvider strategy: mock | ollama
├── models.py             imports all models (metadata registry)
├── seed.py               synthetic dataset generator (needs a migrated schema)
└── main.py               app factory: routers, CORS, error handler, /health
backend/migrations/       Alembic: env.py + versions/ (schema is owned here, not by the app)
docker-compose.yml        PostgreSQL 17 + pgvector on 127.0.0.1:5433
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

## 3. Event-driven core
`EventBus.publish(db, event)` calls subscribers **synchronously inside the caller's
transaction**. Trade-off: simple and atomic (audit row can never be missing for a committed
change) but a slow handler slows the request, and handlers can't run on another machine.
Evolution path (documented in DESIGN_DECISIONS.md): transactional **outbox** table + worker
when we need async automations (M6) or multiple instances.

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

## 5. Infrastructure
```mermaid
flowchart LR
    subgraph Host[Developer machine]
        API[uvicorn app.main:app] -- psycopg 3, 127.0.0.1:5433 --> PG
        ALE[alembic upgrade head] --> PG
        subgraph Docker
            PG[(pgvector/pgvector:pg17<br/>medops + medops_test)]
        end
        OLL[Ollama :11434] -.optional.- API
    end
```
Implemented (M2): `db` service. Target (M7): add `backend` and `frontend` images to the same
Compose file. No Redis until a feature needs cross-process state.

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
