# Final verification report (2026-11-27, after Milestone 7 — feature freeze)

Everything below was **run on the development machine** (Windows 11, Docker Desktop 29.8,
Compose v5.5, Python 3.12.5, Node 24.14, Ollama with `llama3.2` + `nomic-embed-text`) and
the output was observed. Three levels must not be confused:

| Level | Status |
|---|---|
| **Local verification** | done — everything in this report |
| **GitHub CI** (`.github/workflows/ci.yml`) | **green** on the public repo https://github.com/anaskhan58/medops-ai ([run 46047964684](https://github.com/anaskhan58/medops-ai/actions/runs/46047964684): lint + SQLite tests, PostgreSQL + pgvector tests, frontend lint/types/tests/build + API-contract check). E2E and Docker builds are not part of CI |
| **Production deployment** | **none** — nothing deployed to any server or cloud; no uptime, load, compliance or scalability claims |

## 1. Automated tests
| Suite | Command | Result |
|---|---|---|
| Backend, SQLite (in-memory) | `uv run pytest` | **211 passed, 7 skipped** (72.9 s); the 7 need PostgreSQL |
| Backend, PostgreSQL 17 (Docker) | `MEDOPS_TEST_DATABASE_URL=… uv run pytest --cov=app` | **218 passed**, coverage **93 %** (3,266 statements, 235 missed) (108.6 s) |
| Backend lint | `ruff check .`, `ruff format --check .` | clean (118 files) |
| Frontend unit/component | `npm test` (Vitest) | **40 passed** (5 files) |
| Frontend static checks | `npm run lint`, `npm run typecheck` | clean |
| Frontend production build | `npm run build` | passed locally at M6 (`/documents/[id]` partial prerender); with the final M7 config it passed inside the Docker image build (not re-run locally, to save disk) |
| **E2E (Playwright 1.65.1, Chromium)** | `npm run e2e` against the Docker stack | **6 passed** (16.0 s), run twice (before and after the final API image rebuild) |

Concurrency tests (PostgreSQL only) include: 5 threads double-booking the same slot/patient
(exactly one wins), simultaneous proposal confirmations, 4 workers × 40 outbox events (each
processed once, `attempts = 1`), and two workers racing duplicate events (UNIQUE key → one
task). The two outbox race tests were repeated 5× — 5/5 green.

## 2. Live model evaluations (synthetic data, local models, no paid API)
| Eval | Set | Result |
|---|---|---|
| Documents, rules only | 13 docs (7 labelled, 4 prose, 2 injection), 59 field slots | type 13/13; fields **41/59**, 0 wrong-but-valid, 0 model calls |
| Documents, rules + llama3.2 (first run) | same | 13/13; **56/59**, **2 wrong-but-valid**; 5 calls, 79.2 s |
| Documents, rules + llama3.2 (after fixes) | same | 13/13; **55/59**, **0 wrong-but-valid**; 4 calls, 50.9 s |
| Same, via the OpenAI-compatible provider (Ollama `/v1`) | same | 13/13; **55/59**, 0 wrong-but-valid; 4 calls, 54.4 s |
| Provider smoke test (`scripts/check_llm.py`, OpenAI-compatible → Ollama) | 3 calls | chat ok 7.80 s; structured ok 3.35 s; embedding ok 0.90 s (768-d) |
| RAG retrieval (M4) | 22 questions | mock hit@1 0.82; nomic-embed-text hit@1 0.95, hit@4 1.00, MRR 0.98; guardrails 19/19 |
| Agent router / extraction (M5) | 27 routing, 6 extraction | routing rules 24/27, + LLM 25/27; extraction with LLM 6/6 per field |

Caveats: all sets are small and written by the same author as the system; the document fixes
were made after seeing the document eval, so it is a regression check, not a held-out
benchmark; LLM results vary between runs.

## 3. Browser verification
- **M6, in-app browser (dev servers, Ollama-backed API):** prompt-injection sample → `low`,
  0 model calls, reasons shown; approve seeded referral → Run now → "Processed 2, retried 0,
  failed 0" → review task closed + booking task created; Start → In progress, owner "You".
- **M7, Playwright against Docker:** see §1 (sign-in redirect round trip, intake → approval →
  worker-created task, injection flagged, clinician blocked, headers, login rate limit).

## 4. Docker / deployment checks (local)
| Check | Observed |
|---|---|
| `docker compose build` | `medops-backend:local` 620 MB, `medops-web:local` 328 MB |
| `docker compose up -d --build` | db healthy → migrate exited 0 (migrations at head; seed skipped, data present; knowledge base embedded: 8 docs, 42 chunks) → api healthy → worker up → web healthy |
| Readiness | `{"status":"ok","schema_revision":"e3a9c4b1f2d6","expected":"e3a9c4b1f2d6"}` |
| DB outage drill | db stopped → `/health/live` 200, `/health/ready` 503 "database unavailable"; db started → ready 200 without restarting the API |
| Worker shutdown | SIGTERM → "shutdown requested" → "worker stopped" in ~1.8 s |
| Logs | JSON lines; after disabling uvicorn's access log, a search term in a query string appeared 0 times in API logs |
| Backup / restore drill | 68,259-byte dump; restore 1 s; **12/12 tables equal row counts**; revision preserved; scratch DB dropped |

## 5. Git history
`d0f58e4` M1 · `35a70f2` M2 · `fb54ffd` M3 · `df2b3d2` M4 · `d17efaf` M5 · `d610fc9` M6 ·
`5bd19fe` M7 · `891e9a9` regenerated API types (first CI run caught them stale) · CI-status
docs update. Pushed to GitHub (public) with the owner's approval on 2026-11-27. Secrets: `.env` files are git-ignored; `.env.example`
templates are committed with placeholder/local-only values.

## 6. Known limitations
Single instance of each service; in-process rate limits; no metrics/alerting; no outbox
retention; manual backups (RPO = last dump); plain-text documents only; uncalibrated
confidence indicator; heuristic injection tripwire; small single-author evals; no refresh
tokens/revocation; `'unsafe-inline'` CSP; DB superuser in dev; UTC-only clinic hours.
Details: docs/SECURITY.md, docs/RELIABILITY.md, learning/PROJECT_MASTERY.md.

## 7. Deferred (not built, by decision)
Any external deployment · TLS/reverse proxy ·
Redis/broker/Kubernetes · PDF/OCR intake · FHIR · email/SMS · multi-tenancy · load testing.

## 8. Resource note
Disk was constrained during M7 (≈8.3 GB free on C:). No further Docker builds or model
downloads were made after the stack was verified; Playwright installed Chromium only.
