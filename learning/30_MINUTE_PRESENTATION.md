# 30-minute project presentation

Structure is final; slides marked ⏳ are filled in when their milestone ships (no placeholder
claims). Target: 20 min talk + 10 min Q&A.

| # | Min | Slide | Content | Status |
|---|---|---|---|---|
| 1 | 1 | Title | MedOps AI — agentic healthcare operations; synthetic data; no clinical advice | ✅ |
| 2 | 2 | Problem | Clinic admin load: scheduling conflicts, repeated policy questions, paperwork, reporting | ✅ |
| 3 | 1 | Scope & ethics | What it does / deliberately doesn't (diagnosis), synthetic data, local LLMs | ✅ |
| 4 | 2 | Architecture | Modular monolith diagram (docs/ARCHITECTURE.md §1), why not microservices | ✅ |
| 5 | 3 | Scheduling deep dive | Overlap condition, indexes, race condition + row lock, FSM, availability sweep O(S+A) | ✅ |
| 6 | 2 | Security | bcrypt, JWT pitfalls blocked, RBAC dependency factory, audit w/o PHI, gaps list | ✅ |
| 7 | 1 | Event-driven core | Sync bus → audit; path to outbox | ✅ |
| 8 | 2 | Data & infra | Compose Postgres 17 + pgvector; Alembic as release step; drift test; exclusion constraints; negative-control table (5/5 vs 1/1); dashboard query templates | ✅ |
| 9 | 2 | Dashboard demo | Live: login → KPIs → book → **two tabs, same slot → 409 + refreshed slots** → cancel; BFF diagram (ARCHITECTURE §6) | ✅ |
| 10 | 2 | RAG assistant | Pipeline diagram (ARCHITECTURE §4a), eval table mock vs nomic, threshold sweep, live: policy question with citations → medical question refused in 0 ms → out-of-scope "no answer"; the llama paraphrase slip | ✅ |
| 11 | 2 | Multi-agent | Graph diagram (ARCHITECTURE §4); live: availability (0 model calls) → booking proposal → Confirm → appointment; messy request → 1 LLM call; trace panel; eval table rules vs LLM; the optional-keys bug | ✅ |
| 12 | 2 | Docs + automation | Pipeline diagram (ARCHITECTURE §3b): rules → 1 constrained call → grounding → validation → human review; eval table 41/59 → 56/59 (2 wrong-but-valid) → 55/59 (0); outbox sequence (§3): one transaction, SKIP LOCKED, at-least-once vs effectively-once; live: upload → approve → task appears | ✅ |
| 12b | 1 | Hardening + deployment | Compose stack diagram (§0), probes (DB down → ready 503), rate limits, headers, logs without query strings (the uvicorn access-log find), backup/restore drill 12/12 tables | ✅ |
| 13 | 1 | Testing | 218 backend (PostgreSQL, 93 %), 40 Vitest, 6 Playwright E2E; concurrency tests; CI green on GitHub (and the first red run that caught stale API types); what isn't tested (load, E2E not in CI) | ✅ |
| 14 | 1 | Lessons learned | 2–3 stories from learning/MISTAKES.md | ✅ |
| 15 | 1 | Limitations & next | From PROJECT_MASTERY.md | ✅ |

## Speaker notes — slide 5 (the one to rehearse most)
"A booking is an interval. I use half-open intervals so 10:00–10:30 and 10:30–11:00 don't
clash. Two intervals overlap exactly when each starts before the other ends — that's one
indexed SQL query, filtered to scheduled appointments for this provider *or* this patient.
The subtle bug is a race: two requests both check, both see free, both insert. I lock the
provider's row first, so bookings for the same doctor run one at a time, while different
doctors never wait on each other. I'm also adding a Postgres exclusion constraint so the
database itself refuses overlaps. For showing free slots, a sweep over sorted slots and
bookings gives linear time instead of comparing every slot with every booking."

## Speaker notes — slide 8
"My first version only had the application check plus a row lock on the doctor. I wrote a test
that fires five bookings at the same instant, and it passed — but a passing test proves nothing
unless it can fail. So I removed the database constraint and re-ran it: the same patient got
booked with five doctors at once, every single time, fifteen out of fifteen. The doctor lock
can't help there because each request locks a different doctor. The fix is a PostgreSQL
exclusion constraint: the database itself refuses two scheduled rows for the same patient whose
time ranges overlap. With it, exactly one booking wins every time."

## Speaker notes — slide 9
"The browser never sees the login token — it lives in a cookie JavaScript can't read, and the
Next.js server calls the API on the user's behalf. Pages appear instantly because the frame is
prerendered and the data streams in. Now watch: two tabs, two staff, same 9 o'clock slot.
This one books. This one is stale — it still shows 9:00. Submit… the API refuses with a 409,
and the slot list refreshes itself so the taken time disappears."

## Speaker notes — slide 10
"The assistant answers front-desk questions from the clinic's own policy documents. Medical
or emergency questions are stopped by rules before any model sees them — that's why this
refusal took zero milliseconds. For everything else, the question is embedded, the closest
passages come from PostgreSQL with pgvector, and only passages above a calibrated similarity
threshold reach the local model, which must cite them. The server removes any citation that
doesn't point at a real passage. I measured retrieval: 95% top-1 with real embeddings on my
test set. And here's an honest failure — the 3-billion-parameter model once reworded a rule
incorrectly. The citation lets staff catch that; a faithfulness check is my next step."

## Speaker notes — slide 11
"Staff can just type what they want. A small graph decides: safety check, then routing, then a
specialist. Watch the trace — 'is Dr Rao free tomorrow' took zero model calls and 65
milliseconds because rules understood it. Now a messy one: 'could you squeeze leo okafor in
with the skin doctor at 2pm' — the rules miss the lowercase name, so the local model is asked
for that one field, constrained to a JSON schema. The agent never books. It proposes, I click
Confirm, and the normal booking service runs inside one locked transaction. I measured the
hybrid: patient extraction 3 of 6 with rules, 6 of 6 with the model's help — and I'll show you
the bug where the model was silently dropping fields, and how I proved it was my schema."

## Speaker notes - slide 12
"Two numbers matter on this slide. With rules only, 41 of 59 fields; with the local model,
56 - but two of those were *wrong values that looked valid*, which is the dangerous kind. One
was my bug ('not urgent' read as urgent); one was the model obeying an injected instruction.
After the fixes: 55 correct, zero wrong-but-valid, and the four missing are the injection
document where I switch the model off on purpose. And I'll be honest - I fixed against this
set, so it's a regression check, not a benchmark."

## Demo checklist (final: Docker stack)
`docker compose up -d --build` → http://localhost:3001; follow the five-minute script in
PROJECT_MASTERY.md. Backup: `scripts/backup.sh` then `scripts/restore-drill.sh`.

## Demo checklist (from source, M5)
`docker compose up -d db`, `alembic upgrade head`, seed (`python -m app.seed --reset`), start
API and `npm run dev`; console demo above; then API view: open `/docs`, `/health` (shows revision), login as staff, dashboard summary, show
availability, book, re-book same slot → 409, login as provider → 403 on booking, admin →
audit log. Optional: run `pytest tests/test_concurrency.py` live against Postgres.
