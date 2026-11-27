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

## Spaced-repetition schedule
Day 1 learn → Day 2 → Day 4 → Day 7 → Day 14. Re-test only the rows you missed.
