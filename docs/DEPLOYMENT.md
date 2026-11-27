# Deployment

## Current state (M1)
Local only. No container images, no hosted deployment. Nothing has been deployed.

## Local run
```powershell
cd backend
copy .env.example .env      # optional; defaults work for dev
uv sync
uv run python -m app.seed --reset
uv run uvicorn app.main:app --reload --port 8000
```

## Configuration
All settings are env vars with prefix `MEDOPS_` (see `backend/.env.example`,
`app/core/config.py`). Production **must** set `MEDOPS_ENVIRONMENT=production` and a strong
`MEDOPS_JWT_SECRET`, otherwise startup fails by design.

## Planned (M2 / M7)
- `docker-compose.yml`: `db` (pgvector/pgvector:pg16), `backend`, `frontend`, optional `ollama`.
- Backend Dockerfile: multi-stage, `uv sync --frozen --no-dev`, non-root user, `uvicorn` with
  `--proxy-headers`.
- Alembic `upgrade head` as a release step (not on app startup).
- CI: lint + tests on every push (workflow file exists; first GitHub run pending a push).
- Any external deployment (Render/Fly/Vercel/etc.) requires explicit approval first.
