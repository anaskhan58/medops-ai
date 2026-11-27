# Tech stack

| Concern | Choice (version used) | Why | Considered instead |
|---|---|---|---|
| Language | Python 3.12 | AI/ML ecosystem, typing, fast to build | Node/TS backend (one language with UI, weaker ML libs) |
| Dependency mgmt | uv 0.11 + `uv.lock` | fast, reproducible lockfile, manages venvs | pip + requirements.txt (no lock of transitive deps), Poetry (slower) |
| Web framework | FastAPI 0.165 | type-driven validation, auto OpenAPI, DI via `Depends` | Django (heavier, ORM coupling), Flask (manual validation/docs) |
| Validation | Pydantic 2.14 | same models validate requests and document API | marshmallow |
| ORM | SQLAlchemy 2.1 (sync) | mature, explicit SQL control, DB-portable | SQLModel (thin wrapper, less control), raw SQL |
| DB (dev/test) | SQLite (in-memory for tests) | zero setup, fast isolated tests | Postgres-only (needs Docker on Day 1) |
| DB (main) | PostgreSQL 17.12 + pgvector 0.8.7 (`pgvector/pgvector:pg17` image) | ACID, row locks, exclusion constraints, vectors in same DB | separate vector DB (Pinecone/Qdrant: another system to run) |
| DB driver | psycopg 3.3 (binary) | maintained successor of psycopg2, sync + async, good error diagnostics (`diag.constraint_name`) | psycopg2 (legacy), asyncpg (async-only; we use sync SQLAlchemy) |
| Migrations | Alembic 1.20 | official SQLAlchemy migration tool, autogenerate + hand edits | `create_all` (can't alter), raw SQL files (no model diffing) |
| Coverage | pytest-cov 7.1 | measured, not guessed | — |
| Auth | PyJWT 2.15 + bcrypt 5 | stateless tokens, slow salted hashes | sessions + Redis (needs shared store), passlib (unmaintained) |
| Settings | pydantic-settings | typed env config, validation at startup | os.environ by hand |
| LLM | `LLMProvider` interface: mock, Ollama (`llama3.2`, `nomic-embed-text`) | free local models, deterministic tests | hard-coding one vendor SDK |
| Vector search | pgvector 0.8.7 in the same PostgreSQL, HNSW + cosine; own ~20-line SQLAlchemy type | one database, transactional with the rest, no extra service; no numpy dependency | Qdrant/Pinecone/Chroma (another system), FAISS in-process (no persistence/SQL filters), `pgvector` Python package (pulls numpy) |
| Embeddings | `nomic-embed-text` via Ollama (768-d); offline lexical mock for tests | free, local, good quality for size | OpenAI/Cohere embeddings (paid, data leaves machine) |
| Generation | `llama3.2` (3B) via Ollama, temperature 0; mock extractive answerer | local + free; enough for short grounded answers | larger hosted models (better faithfulness, cost + data-sharing) |
| RAG framework | none — ~300 lines of explicit code | every step visible/testable for interviews; no hidden prompts | LangChain/LlamaIndex (faster to start, more abstraction) |
| Agents | LangGraph 1.2.24 (`StateGraph`, `Runtime` context injection, conditional edges) | explicit, inspectable control flow; typed state; easy to extend with nodes | plain Python dispatch (fine at this size, less structure), CrewAI/AutoGen (more autonomy, less control), LangGraph prebuilt ReAct agent (relies on native tool-calling, unreliable with llama3.2) |
| LLM structured output | Ollama `format=<JSON schema>` (constrained decoding) + Pydantic validation | reliable JSON from a 3B model; schema = contract | native tool-calling (unreliable on small models), regex over free text |
| Frontend framework | Next.js 16.4.6 (App Router, Turbopack, Cache Components) | server components + server actions make a backend-for-frontend natural; streaming | Vite SPA (token would live in the browser; more client code), Streamlit (not a real product UI) |
| UI runtime | React 19.3 | `useActionState` for form state/pending without extra libraries | — |
| Language (web) | TypeScript 5 (strict) | catches API-shape mistakes at compile time | JavaScript |
| Styling | Tailwind CSS 4.3, no component library | fast, consistent, zero runtime; fewer deps to justify | shadcn/ui + Radix (good, but more surface for an MVP) |
| API types | openapi-typescript 7.13 (generated from FastAPI) | one source of truth; CI drift check | hand-written interfaces (drift), tRPC (requires TS backend), orval (heavier codegen) |
| Server-only guard | `server-only` | build fails if session/API code is imported into a client component | — |
| Web tests | Vitest 5 + Testing Library + jsdom | fast, Vite-native, official Next.js guide | Jest (slower setup) |
| E2E tests | Playwright 1.65.1 (Chromium only) | real browser against the Docker stack; auto-waiting | Cypress (heavier, one browser engine per run) |
| Tests | pytest 9, FastAPI TestClient | fixtures, parametrize | unittest |
| Lint/format | ruff | one fast tool for lint + format | flake8 + black + isort |
| CI | GitHub Actions | free for public repos, near the code | — |
| Containers | Docker Compose: db, migrate, api, worker, web (M7); python:3.12-slim + node:24-alpine images, non-root | reproducible multi-service local env | Kubernetes (overkill for MVP) |
| Queue | PostgreSQL transactional outbox + `SKIP LOCKED` worker (M6) | atomic with business writes, no new system | Kafka/RabbitMQ/Celery (more infrastructure, still need an outbox) |
| Cache | **Redis: not used** | only adopt for a cross-process need (e.g. rate limits across instances) | — |
| Hosted LLM option | OpenAI-compatible adapter over httpx (M7) | any compatible endpoint, no SDK lock-in; verified against Ollama `/v1` | vendor SDKs |
| Logging | stdlib `logging` + JSON formatter | no dependency; one JSON object per line | structlog, loguru |
