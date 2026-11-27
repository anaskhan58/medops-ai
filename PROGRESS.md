# Progress log

Only verified facts. Every entry says what was run and what was observed.

## 2026-11-27 — Day 1 — Milestone 1: backend foundation ✅

### Environment inspection
| Tool | Found | Notes |
|---|---|---|
| Python | 3.12.5 (+ uv-managed 3.14) | uv 0.11.26 used for deps |
| Node / npm | 24.14 / 11.9 | for Next.js in M3 |
| Git | 2.46 | |
| Docker | 29.8 CLI, Compose v5.5 | **daemon not running** |
| PostgreSQL | 18.7 native service running | credentials unknown; pgvector not verified |
| Ollama | running; `llama3.2`, `nomic-embed-text` | free local LLM + embeddings |
| Redis | not installed | not needed yet |

### Built
- FastAPI modular monolith: `identity`, `patients`, `scheduling`, `audit` modules + `core`.
- JWT auth (HS256, pinned algorithm, expiry), bcrypt hashing, RBAC (`admin`/`staff`/`provider`).
- Scheduling: half-open interval overlap detection for provider *and* patient, clinic-hours +
  weekday + future-only rules, appointment status state machine, O(S+A) availability sweep.
- In-process event bus; audit-log handler (field names only, never PHI values).
- `LLMProvider` strategy with deterministic `MockLLMProvider` and `OllamaProvider`.
- Synthetic seed: 3 users, 8 providers, 60 patients, 447 appointments over ±14 days.
- GitHub Actions workflow file (not yet run on GitHub — repo not pushed).

### Verification (observed output)
- `uv run pytest` → `36 passed in 27.67s` (SQLite in-memory).
- `uv run ruff check .` → `All checks passed!`
- Live server smoke test (uvicorn + httpx script): health ok; staff login 200; 60 patients;
  8 providers; 16 free slots on an empty future weekday; booking 201; double-booking same slot
  409 `provider already has an appointment in this time range`; staff reading audit log 403;
  12 OpenAPI paths.

### Problems hit and fixed (details in learning/MISTAKES.md)
1. Windows MAX_PATH broke loading compiled `.pyd` files → venv moved to a short path.
2. `email-validator` rejects the reserved `.test` TLD → synthetic emails use `example.com`.
3. A test assumed bag-of-words embeddings tolerate an extra word → test corrected; limitation documented.

### Not done / not verified yet
- Nothing runs on PostgreSQL yet; concurrency guarantee of `SELECT ... FOR UPDATE` is untested
  (SQLite ignores it). Planned for M2.
- No frontend yet. No agent uses the LLM provider yet.

## Next: Milestone 2 — PostgreSQL + pgvector, Alembic, docker-compose, dashboard summary API.
