# Reliability

What this system guarantees, what it does not, and how each failure behaves. Everything marked
**verified** was observed on the development machine (2026-11-27); nothing here is an uptime
figure. **No availability target (e.g. 99.9 %) is claimed**: the system has run only locally,
as a single instance of each service, with no load testing and no long-running operation.

## Guarantees (and their limits)
| Property | Mechanism | Limit |
|---|---|---|
| A business change and its audit row and outbox event are committed together or not at all | synchronous event bus inside the service's transaction | single database; a lost database means lost events too |
| No double booking | provider row lock + PostgreSQL exclusion constraints | PostgreSQL only (SQLite dev mode relies on the app check) |
| An automation event is eventually processed | outbox row stays `pending` until a worker commits `done`; retries with backoff | *at-least-once*: it can be handled more than once; after 5 failed attempts it stops (`failed`) and needs an admin |
| A business effect happens once per business fact | idempotency key per fact + UNIQUE constraint | only for effects stored in this DB; a future side effect outside the DB (email, webhook) would need its own idempotency key at the receiver |
| Two workers never process the same event simultaneously | `FOR UPDATE SKIP LOCKED` | PostgreSQL only |
| Approvals and confirmations happen once | row lock + status check in one transaction | - |
| Recoverable data | `pg_dump` backups + restore drill | recovery point = last dump; no WAL archiving / point-in-time recovery |

**Not claimed:** exactly-once delivery, zero data loss, high availability, multi-region, or any
measured throughput. The outbox's guarantee is: *if* the business transaction committed and the
database survives, the event exists and will be attempted until done or `failed`.

## Failure modes
| Failure | Behaviour | Recovery | Evidence |
|---|---|---|---|
| Worker crashes mid-event | transaction never commits → row stays `pending`, its lock is released when the connection drops | another (or the restarted) worker reclaims it; idempotent rule prevents a second effect | test: redelivery of a processed event → still one task |
| Rule raises (bug, bad data) | rollback of that event's writes; attempt recorded in a separate transaction; retry at 5 s, 10 s, 20 s, 40 s | after 5 attempts → `failed`; fix the cause, admin **Retry** in Tasks → Automation outbox | tests: partial write rolled back, backoff timing, `failed`, admin retry |
| Two workers race on duplicate events | both pass the app-level "exists?" check; UNIQUE rejects the second insert → that event is retried and then sees the task | automatic | PostgreSQL test with a barrier; repeated 5x |
| Worker stopped (deploy, `docker compose stop`) | SIGTERM → finishes the current batch → exits | events wait in the table | **verified**: "shutdown requested" → "worker stopped" in ~1.8 s |
| Worker down for a long time | tasks are created late; nothing is lost while the DB is intact | start it; backlog is processed in order | by design (no alerting yet - see gaps) |
| Database unavailable | API requests fail (5xx); `/health/live` 200, `/health/ready` 503 | when the DB returns, the pool reconnects; no API restart needed | **verified** in the Compose stack |
| Schema behind the code | `/health/ready` 503 "schema not at expected revision"; compose won't start the API before `migrate` succeeds | run `migrate` | test |
| Model server down / slow | rules-first paths keep working; structured LLM calls return "no answer" (`ask_structured` catches provider errors), so document fields are left for the reviewer and agent routing uses rules only; the RAG assistant returns a 503-style "model unavailable" error | automatic when it returns | code paths in `agents/context.py`, `assistant/service.py`; tests with a provider lacking structured output and with schema-invalid output (no test kills a live model server) |
| Model returns invalid JSON | Pydantic validation fails → treated as "no answer" | automatic | tests |
| Duplicate document upload / double-click | SHA-256 UNIQUE → 409; approval row lock → second click 409 | - | tests |
| Burst of login attempts or AI calls | 429 + `Retry-After` | waits out the window | tests + E2E |
| Disk/volume loss | data lost since last backup | restore from dump | restore drill **verified** (12/12 tables equal) |

## Operability
- **Logs**: one JSON object per line (`ts`, `level`, `logger`, `msg`, plus fields). API access
  log: `request_id`, `method`, route **template**, `status`, `duration_ms`. Worker: event id,
  name, rules run, outcome. No request bodies, query strings or patient values.
- **Correlation**: `X-Request-ID` in every response and log line.
- **Inspection**: Tasks page → *Automation outbox* (admin): counts by status, recent events,
  attempts, last error, Run now, Retry.

## Gaps (honest list)
- Single instance of every service; no load balancer, no replica database, no failover.
- No metrics/alerting (e.g. on `failed` outbox events or worker lag); logs only.
- No retention job for `outbox_events` / `audit_logs` (tables grow).
- Rate limits and the in-process event bus assume one API process (docs/SECURITY.md).
- No load or soak testing has been done; worker throughput is unmeasured.
- Backups are manual scripts; no schedule, no off-site copy, no encryption of dump files.
