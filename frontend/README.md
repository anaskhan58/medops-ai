# MedOps AI — admin console (Next.js)

Next.js 16 (App Router, Cache Components) + React 19 + TypeScript + Tailwind CSS 4.
It talks only to the MedOps FastAPI backend, server-to-server (backend-for-frontend).

```powershell
npm install
npm run dev            # http://localhost:3000  (needs the API on http://127.0.0.1:8000)
npm test               # Vitest unit + component tests
npm run lint ; npm run typecheck ; npm run build
npm run gen:api        # regenerate src/lib/api/schema.d.ts from openapi.json
```
`MEDOPS_API_URL` (server-only env var) overrides the API address.

Read `AGENTS.md` before changing framework code: this Next.js version differs from older
tutorials (Proxy instead of Middleware, async `cookies()`/`searchParams`, `error.tsx` gets
`retry`, Cache Components rules). Architecture: `../docs/ARCHITECTURE.md` §6.

| Path | Purpose |
|---|---|
| `src/proxy.ts` | optimistic redirect to `/login` when there is no session cookie |
| `src/lib/api/client.ts` | `apiFetch` — the only way to call FastAPI (server-only) |
| `src/lib/session.ts`, `src/lib/dal.ts` | httpOnly session cookie; cached current user |
| `src/app/actions/*` | Server Actions: login/logout, create patient, book, change status |
| `src/app/(console)/*` | authenticated pages: dashboard, patients, appointments, booking |
| `openapi.json` → `src/lib/api/schema.d.ts` | generated API types (CI fails on drift) |
