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
│   └── audit/            audit log (event subscriber) + admin read API
├── llm/                  LLMProvider strategy: mock | ollama
├── models.py             imports all models (metadata registry)
├── seed.py               synthetic dataset generator
└── main.py               app factory: routers, CORS, error handler, /health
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

## 4. AI layer (planned shape)
```mermaid
flowchart LR
    UI[Dashboard chat] --> API[/agents endpoint/]
    API --> SUP[LangGraph supervisor]
    SUP --> SCH[Scheduling agent<br/>tools: availability, book*]
    SUP --> KB[Knowledge agent<br/>RAG over pgvector]
    SUP --> AN[Analytics agent<br/>whitelisted query templates]
    SCH & KB & AN --> LLM[(LLMProvider<br/>mock / Ollama / hosted)]
    SCH --> SVC[scheduling.service]
    KB --> VEC[(pgvector chunks)]
    AN --> RO[(read-only views)]
```
`*` write tools require human confirmation. Agents call the **same services** as the REST API,
so business rules (conflicts, RBAC) are enforced once.

## 5. Deployment shape (target)
Docker Compose locally: `postgres(pgvector)`, `backend`, `frontend`, optional `ollama`.
No Redis until a feature needs cross-process state.
