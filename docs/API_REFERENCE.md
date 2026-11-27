# API reference (v1)

Base path `/api/v1`. Interactive docs: `GET /docs` (Swagger UI), schema: `GET /openapi.json`.
Auth: `Authorization: Bearer <access_token>` from `/auth/login`.
Errors: JSON `{"detail": ...}`. 401 unauthenticated · 403 wrong role · 404 not found ·
409 conflict · 422 validation or business-rule violation · 429 rate limited (`Retry-After`
header) · 503 dependency unavailable. Every response carries `X-Request-ID`.
In production mode (`MEDOPS_ENVIRONMENT=production`) `/docs`, `/redoc` and `/openapi.json` are
disabled.

Roles: **A** = admin, **S** = staff, **P** = provider.

## Ops
| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | none | `{"status":"ok","database":"postgresql","schema_revision":"e3a9c4b1f2d6"}`. `status` becomes `degraded: run alembic upgrade head` if migrations were never applied |
| GET | `/health/live` | none | `{"status":"ok"}` - process is up (no DB access) |
| GET | `/health/ready` | none | 200 `{"status":"ok","schema_revision":…,"expected":…}`; **503** when the DB is unreachable or not at the expected migration |

## Dashboard / analytics
| Method | Path | Roles | Description |
|---|---|---|---|
| GET | `/dashboard/summary` | A S P | Aggregates only (no patient identifiers). Fields: `generated_at`, `total_patients`, `active_providers`, `today` (status counts for the current UTC day), `upcoming_7d` (scheduled per day, today + 6), `last_30d` (`counts`, `no_show_rate` = no_show / (completed + no_show), `cancellation_rate` = cancelled / all; `null` when the denominator is 0), `provider_utilization_7d` (booked scheduled+completed minutes / clinic-hour capacity per active provider) |

All windows are UTC and half-open `[start, end)`. Rates and utilization are **exact ratios**
(not rounded) — clients round once for display (see DD-019).

The frontend's TypeScript types are generated from this API's OpenAPI document:
`uv run python scripts/export_openapi.py` (backend) then `npm run gen:api` (frontend).

## Auth & users
| Method | Path | Roles | Body / params | Returns |
|---|---|---|---|---|
| POST | `/auth/login` | public | `{email, password}` | `{access_token, token_type, expires_in, user}` |
| GET | `/auth/me` | any | — | `UserOut` |
| GET | `/users` | A | — | `UserOut[]` |
| POST | `/users` | A | `{email, full_name, password(8-64), role}` | 201 `UserOut`; 409 duplicate email |

## Patients
| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/patients?q=&limit=20&offset=0` | A S P | `q` matches first/last name or MRN (case-insensitive). Returns `{items,total,limit,offset}` |
| POST | `/patients` | A S | `{first_name, last_name, date_of_birth, phone?, email?}`; MRN generated server-side; DOB not in future |
| GET | `/patients/{id}` | A S P | 404 if unknown |
| PATCH | `/patients/{id}` | A S | partial update; only sent fields change |

## Scheduling
| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/providers` | A S P | active providers |
| POST | `/providers` | A | `{full_name, specialty, department}` |
| GET | `/providers/{id}/availability?date=YYYY-MM-DD&slot_minutes=30` | A S P | free slots inside clinic hours (09:00–17:00 UTC, Mon–Fri), future only |
| GET | `/appointments?provider_id=&patient_id=&status=&start_from=&start_to=&limit=&offset=` | A S P | ordered by `start_at`; datetimes must include timezone |
| POST | `/appointments` | A S | `{patient_id, provider_id, start_at (tz-aware), duration_minutes 10-120, visit_type, notes?}` → 201; 409 provider/patient overlap (from the service check *or* a PostgreSQL exclusion-constraint violation — same message); 422 past / weekend / outside hours / naive datetime |
| GET | `/appointments/{id}` | A S P | |
| PATCH | `/appointments/{id}/status` | A S | `{status}`; allowed only `scheduled → completed | cancelled | no_show` else 422 |

## Admin assistant & knowledge base (M4)
| Method | Path | Roles | Description |
|---|---|---|---|
| POST | `/assistant/ask` | A S P | `{question (3–500 chars)}` → `AskResponse`. 503 if the embedding/LLM service is down |
| GET | `/knowledge/documents` | A S P | indexed documents: slug, title, chunk_count, embedding_model, updated_at |
| POST | `/knowledge/reindex` | A | sync `knowledge_base/` → `{embedding_model, added[], updated[], unchanged[], removed[], chunks_embedded}` |

`AskResponse`:
```json
{
  "query_id": "uuid",
  "status": "answered | no_answer | refused_clinical | refused_emergency",
  "answer": "You can pay through an interest-free payment plan of up to 6 monthly instalments. [1]",
  "grounded": true,
  "sources": [{"n": 1, "document_slug": "billing-and-insurance", "document_title": "Billing and Insurance",
               "heading": "Billing and Insurance — Payment plans", "snippet": "…", "score": 0.6705, "cited": true}],
  "model": "ollama:llama3.2",
  "retrieval_top_score": 0.6705,
  "min_score": 0.65,
  "latency_ms": 10044
}
```
- `refused_*`: no retrieval and no model call (`model: null`, `sources: []`).
- `no_answer`: nothing scored ≥ `min_score`, or the model replied that the documents don't say.
- `grounded: false` on an `answered` response = the model cited nothing valid; show with a warning.
- `[n]` values in `answer` always refer to an entry in `sources` (invalid ones are stripped).

## Operations agent (M5)
| Method | Path | Roles | Description |
|---|---|---|---|
| POST | `/agents/chat` | A S P | `{message (2–500)}` → `AgentResponse`. Never books; booking requests return a pending proposal |
| GET | `/agents/proposals?status=pending` | A S P | your 20 most recent proposals |
| POST | `/agents/proposals/{id}/confirm` | A S (owner or admin) | books via the scheduling service; 404 not yours/unknown, 403 clinician role, 409 already decided / slot taken (→ `failed`), 422 expired |
| POST | `/agents/proposals/{id}/reject` | owner or admin | 409 if already decided |

`AgentResponse`:
```json
{
  "run_id": "uuid",
  "intent": "book | availability | analytics | knowledge | unsupported | refused",
  "route_source": "guardrail | rules | llm | default",
  "status": "answered | needs_confirmation | needs_clarification | refused | no_answer",
  "reply": "Ready to book: Book Omar Okafor (MRN-00000060) with Dr. Anika Rao on Fri 11 Dec 10:30–11:00 UTC (consultation). Please confirm.",
  "proposal": {"id": "uuid", "kind": "book_appointment", "summary": "…", "status": "pending",
               "expires_at": "…", "appointment_id": null, "error": null},
  "options": [{"label": "Book 10:30", "message": "Book MRN-00000060 with Dr. Anika Rao on 2026-12-11 at 10:30 for 30 minutes (consultation)"}],
  "table": {"columns": ["Metric", "Value"], "rows": [["No-show rate", "10.9%"]]},
  "sources": [],
  "trace": [{"node": "route", "detail": "book (by rules)", "duration_ms": 1}],
  "llm_calls": 0,
  "latency_ms": 32
}
```
`options[].message` is a canonical, rule-parsable request: the UI sends it as the next message.

## Documents (M6)
| Method | Path | Roles | Notes |
|---|---|---|---|
| POST | `/documents` | A S | `{filename, text (20-20000 chars)}` → 201 `IntakeDocumentOut`: type, fields (value/raw/source/valid/note), match, candidates, indicator + reasons, `llm_calls`. Always `needs_review`. 409 duplicate text. Rate limited (AI budget) |
| GET | `/documents?status=needs_review&limit=50` | A S | `IntakeDocumentSummary[]`, newest first |
| GET | `/documents/{id}` | A S | full detail incl. text |
| POST | `/documents/{id}/approve` | A S | `{patient_id, fields: {name: corrected value}, doc_type?}`; re-validates; applies contact updates; 409 if not `needs_review`; 422 on missing/invalid fields |
| POST | `/documents/{id}/reject` | A S | `{note (3-300)}` |

## Tasks and automation (M6)
| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/tasks?status=open&limit=100` | A S | ordered by status, due date |
| PATCH | `/tasks/{id}` | A S | `{status?: open/in_progress/done/cancelled, assign_to_me?: bool}`; row-locked; done/cancelled are final (422) |
| GET | `/automation/outbox?status=&limit=50` | A | `{counts: {pending, done, failed}, events: [...]}` |
| POST | `/automation/run` | A | process due events now → `{processed, retried, failed, errors}` (the worker does this continuously) |
| POST | `/automation/outbox/{id}/retry` | A | `failed` → `pending`, attempts reset; 422 for other statuses |

## Rate limits (M7)
| Endpoint(s) | Limit | Key |
|---|---|---|
| `POST /auth/login` | 10 / minute | email address (case-insensitive) |
| `POST /assistant/ask`, `POST /agents/chat`, `POST /documents` | 30 / minute, shared | user id |

## Audit
| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/audit-logs?action=&limit=50` | A | newest first; `detail` holds ids / field names only |

## Example
```http
POST /api/v1/appointments
Authorization: Bearer eyJ...
Content-Type: application/json

{"patient_id":"6f1c...","provider_id":"a2b9...","start_at":"2026-12-18T09:00:00Z",
 "duration_minutes":30,"visit_type":"consultation"}
```
`201` → `{"id":"...","status":"scheduled","start_at":"2026-12-18T09:00:00Z",
"end_at":"2026-12-18T09:30:00Z","patient":{...},"provider":{...}, ...}`
