# Revision sheet — active recall

Cover the right column, answer aloud, then check. Add a ✔ each day you get it right.

## M1 one-liners
| Prompt | Answer |
|---|---|
| Overlap condition for `[s1,e1)` and `[s2,e2)` | `s1 < e2 and s2 < e1` |
| Why half-open intervals? | back-to-back slots don't conflict; durations add cleanly |
| Availability complexity | O(S + A) sweep, one forward-only pointer |
| 401 vs 403 | 401 = not authenticated; 403 = authenticated but not allowed |
| 409 vs 422 | 409 = conflicts with current state; 422 = request content violates rules |
| What does `db.flush()` do? | sends pending SQL in the open transaction (ids assigned), no commit |
| Why lock the provider row? | serialise concurrent bookings → no check-then-insert race |
| What SQLite ignores that Postgres honours here | `SELECT ... FOR UPDATE` |
| Stronger DB-level overlap guarantee | Postgres `EXCLUDE USING gist` on `tstzrange` |
| JWT: signed or encrypted? | signed (integrity), not encrypted (anyone can read payload) |
| How we block `alg=none` | `algorithms=[...]` pinned in `jwt.decode` |
| Why the dummy bcrypt hash? | equal timing for unknown email → no user enumeration |
| Why bcrypt over SHA-256? | slow + salted + tunable cost → brute force expensive |
| Why re-load user on each request? | deactivation/role change takes effect immediately |
| Why UUID PKs? | non-enumerable ids, generated without DB round-trip |
| Why `lazy="raise"` relationships? | make accidental N+1 queries fail loudly |
| `exclude_unset=True` | only fields the client sent → real PATCH semantics |
| Event bus handler timing | synchronous, inside the same transaction → atomic audit |
| Outbox pattern in one line | write event row in same txn, worker publishes later, at-least-once |
| Strategy pattern in this repo | `LLMProvider` with mock / Ollama implementations |
| Why a mock LLM? | deterministic, free, offline tests |
| Feature-hashing embedding weakness | no synonyms/semantics; only shared words |
| Offset pagination problem | deep offsets scan rows; results shift on inserts → use keyset |
| Composite index order rule | leftmost prefix; equality columns before range columns |

## M2 one-liners
| Prompt | Answer |
|---|---|
| Image vs container | template (layers) vs running instance |
| When do `docker-entrypoint-initdb.d` scripts run? | only on first start with an empty data volume |
| Postgres default isolation level | READ COMMITTED |
| Why does check-then-insert race under it? | both transactions read before either commits |
| Exclusion constraint in one line | "no two rows where all these operator comparisons are true" |
| Why `btree_gist`? | GiST index needs it to support `=` on uuid next to `&&` on ranges |
| `tsrange(a, b, '[)')` | half-open range; back-to-back ranges don't overlap |
| Why partial `WHERE status='scheduled'`? | cancelled/completed rows must not block slots |
| Why was the constraint *necessary* for patients? | different providers = different locked rows; measured 5/5 double-bookings without it |
| How does the app turn a constraint error into 409? | catch `IntegrityError`, read `orig.diag.constraint_name`, rollback, raise `ConflictError` |
| Why not `create_all` at startup? | can't alter, no history, multi-instance race, needs DDL rights |
| Autogenerate caveat | always review; it misses things like exclusion constraints, renames |
| Expand/contract | add new nullable → backfill → switch code → enforce/remove old |
| Why `127.0.0.1` not `localhost`? | Windows tries IPv6 `::1` first; it stalled against IPv4-only Docker port |
| Why a connect timeout? | an unreachable DB should fail in seconds, not hang forever |
| No-show rate definition here | no_show / (completed + no_show), null if 0 |
| Negative control | prove a test fails when the fix is removed |
| What does `/health` report now? | DB dialect + Alembic revision (degraded if unmigrated) |

## M3 one-liners
| Prompt | Answer |
|---|---|
| Server vs Client Component | server: async, data, zero JS; client: hooks, events, runs in browser |
| What is a Server Action? | server function callable from a form; our only mutation path |
| `useActionState` returns | `[state, formAction, pending]` |
| Why keep the JWT in an httpOnly cookie? | JS (and XSS) can't read it |
| What is the BFF pattern? | web server holds the session and calls APIs for the browser |
| CSRF defence here | `SameSite=Lax` + Server Actions' same-origin check |
| Open redirect + our fix | `?next=//evil` → only allow same-site paths (`safeNextPath`) |
| proxy.ts job | cheap "cookie present?" redirect; never the real auth check |
| Real authorization lives in | FastAPI RBAC (UI hiding is cosmetic) |
| Cache Components rule | runtime data inside `<Suspense>`; `await connection()` before `new Date()` |
| `◐` in build output | Partial Prerender: static shell + streamed dynamic parts |
| Why no `"use cache"` on patient data | freshness + never share between users |
| Why URL state for filters/booking | no-JS works, shareable, back button, server renders from URL |
| Stale slot booked → what happens | 409 → `refresh()` + error → slot list re-rendered without it |
| How do frontend types stay correct? | generated from OpenAPI; CI fails on drift |
| Double rounding example | 10.945% → 0.1095 → "11.0%" (wrong) vs "10.9%" |
| Why 200 (not 307) for a forged-token page? | shell already streaming; Next injects a client redirect |
| `next/navigation` `redirect()` inside try/catch? | no — it works by throwing |

## M4 one-liners
| Prompt | Answer |
|---|---|
| RAG in one line | retrieve relevant passages, answer only from them, cite them |
| Cosine similarity formula | dot(a,b) / (‖a‖‖b‖) |
| pgvector `<=>` returns | cosine distance = 1 − cosine similarity |
| Our pipeline order | guard → embed → top-k → threshold → generate → verify → audit |
| Why guard before retrieval? | no model call, no cost, nothing sensitive sent anywhere |
| Why per-provider thresholds? | score scales differ per embedding model (0.204 vs 0.668 minima) |
| How the threshold was chosen | eval sweep; keep 100 % answerable (recall-first) |
| Second defence when threshold lets junk through | model must say "couldn't find that" |
| Why store `embedding_model` per chunk? | never compare vectors from different models |
| What makes ingestion idempotent? | hash(chunker version + text) + model id unchanged → skip |
| HNSW vs IVFFlat | graph, better recall/no training vs clustered lists, less memory |
| Why seq scan at 42 rows? | cheaper than the index for tiny tables (planner is right) |
| hit@k / MRR | right item in top k / mean of 1/rank |
| Blind spot of our eval | document-level, small, single-author, no faithfulness |
| How are fake citations handled? | `[n]` outside 1..k stripped; `grounded` flag |
| Can citation checks catch misparaphrasing? | no — needs faithfulness evaluation |
| Mock embeddings are… | lexical feature hashing: shared words only, no synonyms |
| Why no LangChain? | explicit, testable pipeline; nothing hidden |
| What's never audited? | question and answer text |

## M5 one-liners
| Prompt | Answer |
|---|---|
| Our graph | guard → route → scheduling / analytics / knowledge / unsupported |
| How are DB session and user passed to nodes? | LangGraph `Runtime[AgentContext]` (context, not state) |
| What does the trace reducer do? | `operator.add` appends each node's steps |
| When is the LLM called? | only when rules can't route or can't find a needed field |
| Why not native tool-calling? | unreliable on llama3.2; JSON-schema decoding is reliable |
| Why required-but-nullable fields? | optional keys were silently omitted by the model |
| What does the LLM return for a booking? | raw phrases; code parses dates/times and resolves ids |
| Does an agent ever book? | no — it creates a proposal; a human confirms |
| Why a proposals table instead of `interrupt()`? | durable, auditable, no checkpointer, resume = run a service |
| What makes confirm safe twice? | row lock + status check → second confirm 409 |
| Why `book_appointment(commit=False)`? | booking + proposal status in one transaction |
| Slot taken between propose and confirm? | booking rules refuse → proposal `failed`, 409 |
| Routing accuracy | rules 24/27; + llama3.2 25/27 |
| Extraction with fallback | patient 6/6, clinician 6/6 (rules: 3/6, 4/6) |
| Why misroutes are acceptable | no side effects without human confirmation |
| Fuzzy surname cutoff and why | 0.6 — "rau"/"rao" scores 0.667 |

## Spaced-repetition schedule
Day 1 learn → Day 2 → Day 4 → Day 7 → Day 14. Re-test only the rows you missed.

## M6 one-liners
- Outbox row is written **in the same transaction** as the change → no lost/phantom events.
- Worker claim = `FOR UPDATE SKIP LOCKED`, one event per transaction.
- At-least-once delivery, effectively-once effects (idempotency key + UNIQUE).
- Failure → rollback → new transaction records attempt; backoff 5 s ·2^(n-1), cap 300 s; `failed` at 5.
- Documents: rules first, one schema-constrained call for gaps, grounding, code validation.
- Never match a patient by name alone; MRN + DOB disagreement = `conflict`.
- Confidence = checklist with reasons, not a probability; never auto-approves.
- Eval: rules 41/59 → model 56/59 with 2 wrong-but-valid → fixed → 55/59 with 0.

## M7 one-liners
- Live = process up; ready = DB reachable + expected migration (503 otherwise).
- Rate limits: login 10/min per email; AI 30/min per user; in-process (single instance).
- Log route templates, never paths/query strings; uvicorn access log disabled in the image.
- CSP without nonces keeps the static shell; `'unsafe-inline'` is the documented cost.
- Compose: db → migrate (one-shot) → api + worker (same image) → web; ports on 127.0.0.1.
- Backup via `pg_dump -Fc` + `docker compose cp` (never a PowerShell pipe); restore drill compares counts.
