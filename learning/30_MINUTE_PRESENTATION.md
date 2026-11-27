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
| 8 | 2 | Data & infra | Postgres + pgvector, migrations, Docker | ⏳ M2 |
| 9 | 2 | Dashboard demo | Live: login → KPIs → book appointment → conflict | ⏳ M3 |
| 10 | 2 | RAG assistant | Pipeline, chunking, retrieval eval results, refusal guardrail | ⏳ M4 |
| 11 | 2 | Multi-agent | LangGraph supervisor, tools via same services, human confirmation | ⏳ M5 |
| 12 | 1 | Docs + automation | Extraction validation, event-driven rules | ⏳ M6 |
| 13 | 1 | Testing | Test pyramid, counts from latest run, what isn't tested | ✅ (update counts) |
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

## Demo checklist
Seed (`python -m app.seed --reset`), start API, open `/docs`, login as staff, show
availability, book, re-book same slot → 409, login as provider → 403 on booking, admin →
audit log.
