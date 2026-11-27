# Deployment

## Current state (M7)
**Local only.** Nothing has been deployed to any server or cloud. Two verified ways to run:
(A) the full stack in Docker Compose, (B) services from source for development. No paid
service is required for either.

## A. Full local stack (Docker Compose)
```powershell
copy .env.example .env      # then put a generated secret in MEDOPS_JWT_SECRET:
python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up -d --build
docker compose ps           # api (healthy), web (healthy), worker (up), db (healthy)
```
| Service | What it runs | Host port |
|---|---|---|
| `db` | `pgvector/pgvector:pg17`, named volume `medops-pgdata` | 127.0.0.1:5433 |
| `migrate` | one-shot: `alembic upgrade head`; if `MEDOPS_SEED_DEMO_DATA=true`: seed (only if empty) + knowledge ingest | - |
| `api` | `uvicorn app.main:app --no-access-log`, `MEDOPS_ENVIRONMENT=production` | 127.0.0.1:8001 |
| `worker` | `python -m app.worker` (same image as api) | - |
| `web` | Next.js standalone `node server.js` | 127.0.0.1:3001 |

Open http://localhost:3001 (demo accounts: `admin@example.com`, `staff@example.com`,
`provider@example.com`, password from `MEDOPS_SEED_PASSWORD`). Start order is enforced:
`db` healthy → `migrate` completed → `api`/`worker` → `web` after `api` is healthy.

Model provider in the stack: `mock` by default (offline). `MEDOPS_LLM_PROVIDER=ollama` uses an
Ollama running on the host via `host.docker.internal:11434`. `openai` uses any
OpenAI-compatible endpoint (`MEDOPS_LLM_BASE_URL`, `MEDOPS_LLM_API_KEY`) - a hosted one may be
paid and sends prompt text off the machine (docs/SECURITY.md). After changing provider, run
`docker compose run --rm migrate` (re-ingests the knowledge base for the new embedding model).

Images: `medops-backend:local` (API + worker, Python 3.12-slim, uv-locked deps, non-root),
`medops-web:local` (Node 24 alpine, standalone output, non-root). Measured sizes on the dev
machine: 620 MB and 328 MB.

## B. From source (development)
```powershell
docker compose up -d db                 # repo root; first start also creates medops_test
cd backend
$env:UV_PROJECT_ENVIRONMENT = "$HOME\.venvs\medops-ai"   # only needed under a very long path
uv sync
uv run alembic upgrade head
uv run python -m app.seed --reset
uv run python scripts/ingest_knowledge.py
uv run uvicorn app.main:app --reload --port 8000
uv run python -m app.worker             # second terminal: automation worker
cd ../frontend ; npm install ; npm run dev   # http://localhost:3000 (use localhost, not 127.0.0.1)
```
Smoke-test a model server: `uv run python scripts/check_llm.py` (one chat, one structured call,
one embedding; prints timings).

## Health checks
| Endpoint | Meaning | Used by |
|---|---|---|
| `GET /health/live` | process answers; never touches the DB | container liveness |
| `GET /health/ready` | DB reachable **and** at the migration revision this code expects; 503 otherwise | compose `api` health check, load balancers |
| `GET /health` | human-readable summary (kept for compatibility) | people |

Verified: stopping the database → live 200, ready 503 `database unavailable`; starting it
again → ready 200 without restarting the API.

## Backup and recovery
```bash
scripts/backup.sh                 # -> backups/medops-<UTC>.dump (pg_dump custom format)
scripts/restore-drill.sh          # restore the newest dump into a scratch DB, compare row counts, drop it
```
Run from Git Bash (Windows) or any POSIX shell. The dump is moved with `docker compose cp`,
never through a pipe: Windows PowerShell 5.1 re-encodes redirected output and corrupts binary
dumps. `backups/` is git-ignored (dumps contain data).

**Real recovery** (restore over the live database) - stop writers first:
```bash
docker compose stop api worker web
docker compose cp backups/medops-<stamp>.dump db:/tmp/restore.dump
docker compose exec -T db pg_restore -U medops -d medops --clean --if-exists --no-owner /tmp/restore.dump
docker compose start api worker web      # readiness checks the schema revision
```
Drill result (2026-11-27): 68,259-byte dump, restore 1 s, all 12 tables equal row counts,
revision `e3a9c4b1f2d6` preserved. Recovery point = time of the last dump (no WAL archiving
or point-in-time recovery in this setup).

## Release procedure
1. Build images (`docker compose build`).
2. Run `migrate` **once**, as its own step (in production with a migration DB role); it is
   idempotent. Then roll out `api` and `worker` (they never change the schema).
3. `/health/ready` must report the expected revision before traffic is sent.

Migrations must stay backward compatible with the previous app version during rollout
(expand → migrate data → contract).

## Configuration
Env vars with prefix `MEDOPS_` (`backend/.env.example`, `.env.example`, `app/core/config.py`).
Production mode requires a JWT secret of 32+ characters (startup fails otherwise), disables
`/docs`, and the console sets `Secure` cookies. Set `MEDOPS_HTTPS=true` (web) and
`MEDOPS_HSTS_ENABLED=true` (api) only when served over HTTPS.

## CI
`.github/workflows/ci.yml`: lint + SQLite tests; full suite on a PostgreSQL service
container; frontend lint/typecheck/test/build + API-contract drift check. **Green on GitHub**
since 2026-11-27 ([run 46047964684](https://github.com/anaskhan58/medops-ai/actions/runs/46047964684)). The first run failed the contract check (stale
generated types, MISTAKES.md M-033) and was fixed. Docker images and Playwright E2E are
verified locally only (not in CI).

Any external deployment (Render/Fly/Railway/cloud) requires explicit approval first.
