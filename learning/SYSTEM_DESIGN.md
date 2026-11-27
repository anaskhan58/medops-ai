# System design — the whole project on a few pages

Everything here describes code that exists and was run. Numbers come from PROGRESS.md and
docs/VERIFICATION_REPORT.md. If you can explain this file without notes, you can defend the
project.

## 1. Technology inventory (what, version, where, why)
| Layer | Technology (version used) | Where in the repo | One-line reason |
|---|---|---|---|
| Language / deps | Python 3.12.5, uv 0.11.26 (`uv.lock`) | `backend/` | AI ecosystem + reproducible locked installs |
| API | FastAPI 0.165, Starlette 1.10, Pydantic 2, pydantic-settings | `app/main.py`, `modules/*/router.py` | typed validation + OpenAPI for free |
| ORM / migrations | SQLAlchemy 2.1 (sync), Alembic 1.20, psycopg 3.3 | `app/core/database.py`, `migrations/` | explicit SQL control; schema owned by migrations |
| Database | PostgreSQL 17 + pgvector 0.8.7 (Docker); SQLite for fast tests | `docker-compose.yml` | row locks, exclusion constraints, `SKIP LOCKED`, vectors in the same DB |
| Auth | PyJWT (HS256, pinned), bcrypt | `app/core/security.py`, `deps.py` | stateless tokens, slow salted hashes |
| Agents | LangGraph 1.2.24 `StateGraph` | `modules/agents/graph.py` | explicit, inspectable control flow |
| LLM access | own `LLMProvider` interface: mock, Ollama, OpenAI-compatible (httpx) | `app/llm/` | swap models by config; deterministic tests |
| Local models | Ollama `llama3.2` (3B) + `nomic-embed-text` (768-d) | external | free, data stays on the machine |
| Queue | PostgreSQL transactional outbox + worker | `modules/automation/` | atomic with business writes; no broker |
| Logging | stdlib logging + JSON formatter | `app/core/logging.py`, `middleware.py` | queryable logs without a dependency |
| Frontend | Next.js 16.4.6 (App Router, Cache Components), React 19.3, TypeScript, Tailwind 4 | `frontend/` | backend-for-frontend: token never reaches browser JS |
| API types | openapi-typescript 7.13 | `frontend/src/lib/api/schema.d.ts` | one source of truth for shapes |
| Tests | pytest 9 (+cov), Vitest, Testing Library, Playwright 1.65.1 | `backend/tests`, `frontend/src/**/*.test.tsx`, `frontend/e2e` | unit → API → DB concurrency → browser |
| Lint | ruff, ESLint (next config) | | one fast tool per language |
| Packaging | Docker (python:3.12-slim, node:24-alpine), Compose | `backend/Dockerfile`, `frontend/Dockerfile` | reproducible local deployment |
| CI | GitHub Actions: SQLite job, PostgreSQL + pgvector service job, frontend job with API-contract drift check (**green**) | `.github/workflows/ci.yml` | every push is tested on both databases |

Deliberately absent: Redis, Kafka/RabbitMQ/Celery, Kubernetes, microservices, LangChain,
a separate vector DB. Each has a "when would you add it" answer in §7.

## 2. Every AI component and its responsibility
"Agent" here means a LangGraph node that decides something. Only the M5 graph is agentic;
document intelligence is a pipeline (fixed steps) that uses a model for one bounded step.

| Component | Responsibility | Uses the LLM for | Can it change data? |
|---|---|---|---|
| `guard` node | refuse clinical/emergency messages before anything else | nothing (rules) | no |
| `route` node (supervisor) | pick intent: book / availability / analytics / knowledge / unsupported | only when rules are unsure: pick one value from an enum (`RouteChoice`) | no |
| Scheduling agent | understand a booking request, resolve clinician/patient/date/time, check the slot, ask clarifying questions with one-click options | fill raw phrases rules missed (`BookingFields`); code parses and resolves them | **only** creates a `pending` proposal; a human confirms |
| Analytics agent | answer metric questions | choose a metric from an enum | no (fixed read-only functions) |
| Knowledge agent | policy questions via the RAG pipeline (M4) | embed + generate a grounded, cited answer | no |
| Admin assistant (M4) | same RAG pipeline behind `/assistant/ask` | embed + generate | no |
| Document intelligence (M6) | classify, extract, validate, match, score, queue for review | classify only on rule tie / no signal; one extraction call for missing required fields; grounded | **no** - only a person's approval applies anything |
| Automation rules (M6) | turn events into tasks | nothing (deterministic) | creates/closes tasks, idempotently |

Common principles: guardrails before models; rules first; model output is JSON-schema
constrained, Pydantic-validated and re-checked by code; no autonomous side effects.

## 3. High-level design (HLD)
```
Browser ──► web (Next.js BFF) ──server-to-server, Bearer JWT──► api (FastAPI)
                                                              │  ├─ core: config, security, deps, events, middleware, ratelimit
                                                              │  ├─ modules: identity, patients, scheduling, analytics,
                                                              │  │           knowledge, assistant, agents, documents, automation, audit
                                                              │  └─ llm: mock | ollama | openai-compatible ──► model server (optional)
                                                              ▼
                                                     PostgreSQL 17 + pgvector  ◄── worker (outbox delivery)
                                                              ▲
                                                     migrate (alembic upgrade head, one-shot)
```
- One deployable API (modular monolith) + one worker process, same image.
- Integration through the database: the worker never calls the API.
- The browser never calls the API; the JWT lives in an httpOnly cookie on the Next.js server.

## 3b. Low-level design (LLD) — the important units
| Unit | Signature / shape | Key behaviour |
|---|---|---|
| `EventBus.publish(db, event)` | `core/events.py` | calls handlers synchronously in the caller's transaction |
| `audit.handlers.write_audit_log` | handler | one `audit_logs` row, metadata only |
| `automation.outbox.enqueue` | handler | `outbox_events` row only for events some rule subscribes to |
| `scheduling.service.book_appointment(db, data, actor, commit=True)` | | provider `FOR UPDATE`, overlap query, insert, exclusion constraint backstop, publish, commit |
| `agents.service.confirm_proposal(db, id, user)` | | lock proposal, expiry check, `book_appointment(commit=False)`, one commit |
| `documents.extraction.extract(text, llm, today) -> Extraction` | | tripwire → classify → rules → ≤1 LLM call → normalise → grounding |
| `documents.service.match_patient(db, fields) -> (method, candidates)` | | MRN(+DOB) → name+DOB → never name only |
| `documents.service.assess(extraction, method) -> (level, reasons)` | | checklist downgrade: high → medium → low |
| `documents.service.approve(db, id, patient_id, overrides, doc_type, actor)` | | lock, status check, re-validate, apply, publish, commit |
| `automation.rules.create_task_once(db, key, event, **fields)` | | exists? → skip; else insert + flush (UNIQUE backstop) |
| `automation.worker.process_batch(session_factory, limit, now)` | | per event: claim (`SKIP LOCKED`) → handle → done + commit; on error rollback → `_record_failure` |
| `core.ratelimit.RateLimiter.hit(key)` | | sliding window deque per key; raises `RateLimitedError(retry_after)` |
| `core.middleware.install(app, settings)` | | request id, JSON access log (route template), security headers |
| `LLMProvider` | `complete`, `complete_json(messages, schema)`, `embed`, ids | strategy; `CountingLLM` wraps to count calls |

## 4. Request lifecycles (trace these out loud)
**A. Upload → review → approve → task (the M6 story)**
1. Staff pastes text on `/documents` → React `useActionState` submits the Server Action
   `uploadDocument` (runs on the Next.js server).
2. `apiFetch` reads the JWT from the httpOnly cookie, `POST /api/v1/documents`.
3. FastAPI middleware assigns a request id. Dependencies: `OpsUser` (JWT → user → role),
   `ai_rate_limit` (30/min per user), `get_llm`.
4. `documents.service.upload`: normalise text, SHA-256 → 409 if seen. `extract()` with a
   `CountingLLM`. `match_patient`, `assess`. INSERT document; `publish(document.processed)` →
   audit row + outbox row. **COMMIT** (all three together). 201.
5. Server Action `redirect`s to `/documents/{id}`; the page streams the detail inside
   `<Suspense>`.
6. Worker (every 2 s): claim the outbox row with `FOR UPDATE SKIP LOCKED` → `document_review`
   rule → `create_task_once("review_document:<id>")` → mark done → COMMIT.
7. Reviewer approves: `approve()` locks the document row, re-validates corrections, (contact
   update → `update_patient(commit=False)`), sets approved, publishes `document.approved` →
   audit + outbox, COMMIT.
8. Worker: `close_review_task` (review task → done) and `referral_follow_up`
   (`referral_booking:<id>` task). Both idempotent.

**B. Booking from the agent** - message → guard → route (rules, else LLM enum) → scheduling
agent (rules parse, LLM fills phrases, code resolves) → `slot_problem` → proposal row (pending,
15 min) → human Confirm → `confirm_proposal` (lock, expiry, `book_appointment(commit=False)`,
one commit) → `appointment.booked` → audit + outbox (short-notice rule may create a task).

**C. RAG question** - guard (0 model calls on refusal) → embed → pgvector HNSW top-k filtered
by embedding model id → per-provider threshold → grounded prompt → generate → strip invalid
citations → output guard → answer + sources; audit stores status/score/model only.

## 5. Database schema and transaction behaviour
Tables: `users`, `patients`, `providers`, `appointments` (exclusion constraints on provider
and patient time ranges), `audit_logs`, `knowledge_documents`, `knowledge_chunks`
(`vector(768)` + HNSW), `agent_proposals`, `documents`, `tasks` (UNIQUE `idempotency_key`),
`outbox_events` (index on `status, next_attempt_at`). Full columns: docs/DATABASE_SCHEMA.md.

Transaction rules to state in an interview:
- **One business operation = one transaction**, including its audit and outbox rows.
- **Lock what you check**: provider row before the overlap check; proposal row before
  confirming; document row before approving; task row before changing status.
- **Constraints are the backstop** for races the application check cannot see: exclusion
  constraints (bookings), UNIQUE `idempotency_key` (tasks), UNIQUE `sha256` (documents).
- **Worker**: one event per transaction; the failure is recorded in a *new* transaction after
  rollback (the original one is gone).
- Isolation level: PostgreSQL default READ COMMITTED; correctness comes from locks and
  constraints, not from SERIALIZABLE.

## 6. Important files (open these in an interview)
`backend/app/modules/automation/worker.py` (claim/backoff/failure), `rules.py` (idempotency),
`outbox.py` (atomic enqueue); `documents/extraction.py` (rules, LLM fallback, grounding,
tripwire), `documents/service.py` (match, assess, approve); `scheduling/service.py`
(locking + constraints); `agents/graph.py`, `agents/context.py` (`ask_structured`);
`assistant/service.py` (RAG); `core/middleware.py`, `core/ratelimit.py`; `migrations/versions/`;
`tests/test_automation.py`, `test_concurrency.py`; `frontend/src/lib/api/client.ts`,
`session.ts`, `app/actions/*.ts`; `docker-compose.yml`.

## 7. Decisions and alternatives (short form; full list: docs/DESIGN_DECISIONS.md)
| Decision | Chosen | Rejected alternative | Revisit when |
|---|---|---|---|
| Architecture | modular monolith | microservices | independent teams/scaling needs appear |
| Events | sync bus + transactional outbox | Kafka/RabbitMQ/Celery | many consumers, cross-service events, high volume |
| Delivery | at-least-once + idempotency keys | "exactly-once" claims | never claim it; add receiver-side keys for external effects |
| Worker coordination | `SKIP LOCKED` | leader election / Redis locks | DB polling becomes a measured bottleneck |
| Vectors | pgvector in the same DB | Pinecone/Qdrant | millions of vectors or specialised filtering |
| LLM use | rules first, ≤1 constrained call | LLM for everything | rules coverage drops / richer documents |
| Agent actions | proposals + human confirm | autonomous tool calls | never for patient-affecting writes |
| Confidence | validation checklist | model "confidence" number | labelled outcomes exist to calibrate |
| Rate limiting | in-process | Redis | more than one API instance |
| Frontend auth | BFF + httpOnly cookie | token in localStorage | - |
| Deployment | Docker Compose | Kubernetes | multi-node, autoscaling, rolling deploys |

## 8. Trade-offs you accepted (and can defend)
- **Polling latency** (≤2 s + backoff) instead of push - simpler and durable.
- **DB as queue**: extra write per event and polling load; fine at clinic scale, measurable.
- **Rules first**: brittle to unseen phrasings, but zero cost, instant, explainable; the model
  covers the long tail and the eval shows exactly where.
- **Human review of every document**: slower throughput, much lower risk.
- **`'unsafe-inline'` CSP** to keep static prerendering; still blocks third-party script loading.
- **In-process rate limits**: correct for one instance only (documented).
- **Synchronous SQLAlchemy**: simpler mental model; throughput per process is lower than async.
- **Small local model**: free and private, but weaker routing on chit-chat (measured).

## 9. Failure scenarios and recovery (details: docs/RELIABILITY.md)
Worker crash mid-event → row stays pending → reprocessed; idempotent rule → one task.
Handler bug → rollback, backoff, `failed` after 5 → admin retry after the fix.
Duplicate events racing → UNIQUE rejects one → retried → no duplicate task.
DB down → ready 503, live 200 → automatic recovery when DB returns (verified).
Model down → rules paths keep working; fields left for the reviewer; RAG returns 503.
Prompt injection → tripwire disables the model, grounding + validation + human review.
Data loss → restore from `pg_dump` (drill verified, 12/12 tables equal); RPO = last backup.

## 10. Whiteboard walkthrough (≈5 minutes, draw in this order)
1. Left: `Browser` → `Next.js (BFF)`; write "httpOnly JWT cookie" under it.
2. Middle: big box `FastAPI` with a `core` band and module columns; circle `documents`,
   `agents`, `automation`.
3. Bottom: cylinder `PostgreSQL + pgvector`; inside it draw three small tables: `documents`,
   `outbox_events`, `tasks (UNIQUE key)`.
4. Draw one transaction bracket around "document row + audit row + outbox row". Say
   "no dual write".
5. Right: box `worker ×N` with arrows to the outbox labelled `FOR UPDATE SKIP LOCKED`; then an
   arrow to `tasks` labelled `idempotency_key`. Say "at-least-once in, effectively-once out".
6. Top right: cloud `LLM (optional)` with a dashed arrow from `documents` and `agents`
   labelled "rules first, one JSON-schema call, grounded, validated".
7. Human icon next to `documents` and `agents`: "nothing patient-affecting without a person".
8. Finish with failure arrows: worker crash (pending → retry), DB down (ready 503), model down
   (rules only).
