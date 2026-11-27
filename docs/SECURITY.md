# Security

Scope: portfolio MVP on synthetic data. **Not** HIPAA-compliant and not production-ready;
this file lists what is implemented and what is missing, honestly.

## Implemented (M1)
| Control | Where | Detail |
|---|---|---|
| Password hashing | `core/security.py` | bcrypt, per-password salt, 72-byte limit enforced |
| Login enumeration resistance | `identity/service.authenticate` | same 401 message + dummy bcrypt check when email unknown (equal timing) |
| JWT | `core/security.py` | HS256, **algorithm pinned on decode** (blocks `alg=none`/alg-swap), `exp`/`iat`/`sub` required, `type=access` claim; tested for tamper, expiry, `none` |
| Production secret guard | `core/config.py` | app refuses to start with the dev JWT secret when `environment=production` |
| RBAC | `core/deps.require_roles` | admin / staff / provider checked on every write route; tests cover 403s |
| Input validation | Pydantic schemas | lengths, email format, phone pattern, DOB not future, tz-aware datetimes, duration bounds, pagination limits |
| SQL injection | SQLAlchemy | all queries parameterised; search `ilike` uses bound params |
| Non-enumerable ids | UUID PKs | |
| Audit trail | event bus → `audit_logs` | who/what/when; **field names only, never PHI values** (tested) |
| Data minimisation | schemas | `hashed_password` never serialised; no clinical fields exist |
| CORS | `main.py` | allow-list from `MEDOPS_CORS_ORIGINS` |
| Integrity under concurrency | PostgreSQL exclusion constraints | DB refuses overlapping bookings even if app logic is bypassed or races (M2) |
| Dev DB exposure | `docker-compose.yml` | published on `127.0.0.1:5433` only; credentials are local-dev values, documented as such |
| Test-DB wipe guard | `tests/conftest.py` | suite refuses to drop a schema unless the DB name ends in `_test` |
| Least-privilege-ready | DD-012 | app doesn't need DDL rights at runtime (migrations are a separate step) |
| Dashboard data minimisation | `analytics` | aggregates only, no identifiers → safe for every role |
| Token storage (web) | `frontend/src/lib/session.ts` | JWT in `httpOnly`, `SameSite=Lax`, `Secure` (prod), `maxAge` = token lifetime; verified `document.cookie` can't see it |
| No browser → API path | `frontend/src/lib/api/client.ts` | only the Next.js server calls FastAPI (`server-only` import guard); API URL is a non-public env var |
| Open-redirect guard | `safeNextPath` | `next` after login must be a same-site path; rejects `//host`, `/\host`, absolute URLs (unit-tested) |
| CSRF | cookie `SameSite=Lax` + Server Actions | Next.js Server Actions reject cross-origin POSTs (Origin vs Host check) |
| Error hygiene | `(console)/error.tsx` | production shows a digest, never server error text |
| UI role hiding | `lib/roles.ts` | cosmetic only — FastAPI RBAC is the enforcement (verified: clinician gets no booking UI) |

## Known gaps (to address before any real use)
- No rate limiting / lockout on `/auth/login` (brute force). Plan: per-IP + per-account limiter.
- No refresh tokens or revocation; stolen token valid ≤ 60 min.
- No HTTPS termination config (would be at reverse proxy).
- No encryption at rest beyond what the DB provides; no field-level encryption for PII.
- Audit log is append-only by convention, not enforced (no DB-level immutability).
- No Content-Security-Policy / security headers on the Next.js app yet (planned M7).
- Logout deletes the cookie but the JWT itself stays valid until expiry (no server revocation).
- Dependency scanning (pip-audit / Dependabot) not yet in CI.
- The app connects as the Postgres superuser `medops` in dev. Production should use a separate
  migration role (DDL) and an app role with only DML rights on these tables.

## AI-specific threats (for M4–M6)
- **Prompt injection** via uploaded documents / knowledge base → retrieved text treated as data,
  tools gated by RBAC of the *human* user, write actions need confirmation.
- **Data exfiltration through the analytics agent** → no free-form SQL; whitelisted query
  templates over read-only views.
- **Clinical advice** → refusal guardrail + tests.
- **PHI sent to third-party LLMs** → default provider is local (Ollama) or mock.
