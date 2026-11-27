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

## Spaced-repetition schedule
Day 1 learn → Day 2 → Day 4 → Day 7 → Day 14. Re-test only the rows you missed.
