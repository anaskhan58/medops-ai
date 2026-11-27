# Deployment

## Current state (M2)
Local only. Nothing has been deployed anywhere. Only the database runs in a container.

## Local environment
```powershell
docker compose up -d db                 # repo root; first start also creates medops_test
docker compose ps                       # wait for "healthy"
cd backend
copy .env.example .env                  # optional; defaults point at the Compose DB
uv sync
uv run alembic upgrade head
uv run python -m app.seed --reset
uv run python scripts/ingest_knowledge.py      # index the assistant's documents
uv run uvicorn app.main:app --reload --port 8000
```
Using local models: start Ollama with `llama3.2` and `nomic-embed-text` pulled, set
`MEDOPS_LLM_PROVIDER=ollama` for both the ingest script and the API (uvicorn also accepts
`--env-file`). Changing provider requires re-running the ingest script.
Check: `GET http://127.0.0.1:8000/health` → `"status":"ok"` and the current `schema_revision`.

Frontend (second terminal):
```powershell
cd frontend
npm install
npm run dev                             # http://localhost:3000
# production mode: npm run build ; npm run start
```
`MEDOPS_API_URL` (server-only) points the console at the API (default `http://127.0.0.1:8000`).
In production the console must be served over HTTPS (the session cookie is `Secure` there).

### Useful DB commands
```powershell
docker exec -it medops-db psql -U medops -d medops          # SQL shell
uv run alembic current ; uv run alembic history             # where am I / what exists
uv run alembic downgrade -1                                 # roll back one migration
docker compose down                                         # stop (data kept in volume)
docker compose down -v                                      # stop AND delete all DB data
```

## Release procedure (target)
1. Build images (M7: backend multi-stage Dockerfile, `uv sync --frozen --no-dev`, non-root).
2. Run `alembic upgrade head` **once**, as its own step, with a migration DB role; then
   `scripts/ingest_knowledge.py` (idempotent) if documents or the embedding model changed.
3. Roll out app instances (they never change the schema).
4. Verify `/health` revision matches the expected head.

Migrations must be backward compatible with the previous app version during rollout
(expand → migrate data → contract), e.g. add a nullable column first, backfill, then enforce.

## Configuration
Env vars with prefix `MEDOPS_` (`backend/.env.example`, `app/core/config.py`). Production must
set `MEDOPS_ENVIRONMENT=production` and a strong `MEDOPS_JWT_SECRET` (startup fails otherwise)
and real DB credentials (never the Compose dev values).

## CI
`.github/workflows/ci.yml`: job 1 lint + SQLite tests; job 2 full suite against a
`pgvector/pgvector:pg17` service container. Not yet run on GitHub.

Any external deployment (Render/Fly/Railway/etc.) requires explicit approval first.
