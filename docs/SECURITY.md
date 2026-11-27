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
- Rate limits are **per process and in memory** (M7): with several API instances the effective
  limit multiplies and counters reset on restart. A shared store (e.g. Redis) is the fix when
  the API is scaled out. Per-IP limiting belongs at the edge (reverse proxy), because behind
  the BFF every login reaches the API from the BFF's address.
- No refresh tokens or revocation; stolen token valid ≤ 60 min.
- No HTTPS termination config (would be at a reverse proxy); HSTS is available behind
  `MEDOPS_HSTS_ENABLED` / `MEDOPS_HTTPS` but off for localhost.
- No encryption at rest beyond what the DB provides; no field-level encryption for PII.
- Audit log is append-only by convention, not enforced (no DB-level immutability).
- The console CSP allows `'unsafe-inline'` scripts (nonces would force fully dynamic
  rendering); it still blocks third-party scripts, framing, plugins and cross-site form posts.
- Logout deletes the cookie but the JWT itself stays valid until expiry (no server revocation).
- No malware scanning or file-type checks: document intake accepts plain text only.
- Dependency scanning (pip-audit / Dependabot) not yet in CI.
- The app connects as the Postgres superuser `medops` in dev. Production should use a separate
  migration role (DDL) and an app role with only DML rights on these tables.

## AI-specific controls (M4, implemented)
| Threat | Control | Evidence |
|---|---|---|
| Medical advice / diagnosis | input guardrail (clinical, emergency) before any model call; output guardrail on dosages/"you should take"/diagnoses | 19/19 guardrail eval; tests assert zero model calls on refusal and output blocking |
| Hallucinated answers | relevance threshold; prompt demands "couldn't find that"; no-answer path | eval threshold sweep; tests for both no-answer paths |
| Fake citations | server strips `[n]` not in the given passages; `grounded` flag | unit test |
| Prompt injection via documents | passages wrapped in `<context>` with explicit "reference material, not instructions" rule; only admins can change the knowledge base (re-index from server files) | prompt unit test; RBAC test (staff → 403 on reindex) |
| PHI leaving the machine | default providers are local (Ollama) or offline (mock) | config |
| PHI in logs | audit stores status/score/model only | test asserts the question text is absent |
| Mixed embedding spaces | model id stored and filtered | test |

Residual risks: rule-based guardrails can be paraphrased around; a small model can still
misparaphrase a passage (observed once); no rate limit on `/assistant/ask` (each call can cost
10–30 s of local compute) — add per-user limits before multi-user use.

## Agent controls (M5, implemented)
| Threat | Control | Evidence |
|---|---|---|
| Agent takes an unwanted action | agents only create proposals; a human confirms; confirmation re-runs every booking rule | tests: nothing booked before confirm; slot taken meanwhile → `failed` |
| Double execution | proposal row lock + single transaction | PostgreSQL two-thread test |
| Acting on someone else's behalf | proposals bound to creator; others get 404 (existence not revealed); clinician role 403 | tests |
| Stale approvals | 15-minute expiry checked at confirm time | test |
| LLM output trusted blindly | JSON-schema decoding + Pydantic validation; invalid output ignored; values re-parsed/resolved by code | test with schema-invalid output |
| Data exfiltration via analytics | only fixed metric functions; LLM picks from an enum | code + tests |
| Medical advice via agents | same input guardrail runs first in the graph | test: refused with 0 model calls |
| PHI in logs | `agent.run` audit has intent/route/status/model-call count only | test |

Residual: no rate limiting on `/agents/chat` (each LLM call costs seconds of local compute);
proposals are confirmable by the creator only within 15 minutes but there is no second-person
approval for sensitive actions.

## Document intelligence + automation controls (M6, implemented)
| Threat | Control | Evidence |
|---|---|---|
| Prompt injection in an uploaded document | (1) rules run first, so most documents never reach the model; (2) instruction-like-text tripwire disables the LLM for that document and forces the indicator to `low`; (3) JSON-schema output + code validation; (4) **grounding**: an LLM value must literally occur in the document; (5) every document needs human approval | eval: injection made llama3.2 output `urgency=urgent` before the fixes, 0 wrong-but-valid after (PROGRESS.md M6); tests for tripwire, grounding, "injection changes nothing" |
| Extracted data applied unreviewed | documents are always `needs_review`; approval re-validates reviewer input server-side; contact updates go through `update_patient` in the approval transaction | tests: invalid override → 422 and patient unchanged; crash after the update → rolled back |
| Wrong patient | matching never uses a name alone; MRN with disagreeing DOB/name → `conflict`, no patient preselected | tests |
| Double approval / double processing | row lock (`FOR UPDATE`) + status check; outbox rows claimed with `SKIP LOCKED`; UNIQUE idempotency keys | concurrency tests on PostgreSQL |
| Duplicate uploads | SHA-256 of normalised text is UNIQUE → 409 | test |
| Patient data in automation payloads | outbox/audit payloads carry ids, types and statuses only | code review + tests |
| Unauthorised access | intake, review and tasks: admin/staff; outbox inspection, run and retry: admin; clinician → 403 | tests + Playwright E2E |

The tripwire is a heuristic and can be evaded by rephrasing; the other layers do not depend
on it. The confidence indicator is a checklist, not a calibrated probability - it must not be
used to auto-approve.

## Hardening (M7, implemented)
| Control | Where | Detail |
|---|---|---|
| Login rate limit | `identity/router.py`, `core/ratelimit.py` | 10 attempts / minute per email → 429 + `Retry-After`; even the right password is refused while blocked (no oracle) |
| AI endpoint rate limit | `core/deps.ai_rate_limit` | 30 requests / minute per user, shared by `/assistant/ask`, `/agents/chat`, document upload (cost + abuse control) |
| API security headers | `core/middleware.py` | `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `CSP: default-src 'none'; frame-ancestors 'none'`, `Cache-Control: no-store` on `/api/*`; HSTS only when enabled |
| Console security headers | `frontend/next.config.ts` | CSP (self only, `frame-ancestors 'none'`, `object-src 'none'`, `form-action 'self'`), `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`; `X-Powered-By` removed |
| No interactive docs in production | `main.py` | `/docs`, `/redoc`, `/openapi.json` → 404 when `environment=production` |
| Strong secret required | `core/config.py` | production refuses a missing, default or < 32-character JWT secret |
| Model traffic | `core/config.py` | Ollama/OpenAI-compatible base URLs must be HTTPS unless the host is local; API keys are `SecretStr` and never appear in errors (tested) |
| Logs without patient data | `core/middleware.py`, `backend/Dockerfile` | access log records the route template, not the path or query string; uvicorn's own access log is disabled in the image (it printed query strings - found during the M7 Docker check) |
| Request correlation | `core/middleware.py` | `X-Request-ID` accepted if well-formed (else replaced - no header injection), returned and logged |
| Containers | Dockerfiles, compose | non-root users, `--frozen` locked dependencies, ports bound to 127.0.0.1, secrets from a git-ignored `.env` |

Data egress: with `MEDOPS_LLM_PROVIDER=openai` and a hosted endpoint, document text and staff
messages leave the machine. That requires a provider agreement (e.g. BAA/DPA) before any
real data; this project uses synthetic data only and was verified against a local endpoint.
