# Session 1 — 2026-07-10

## Goal for this session

Start building the platform described in `structure.md` (generic multi-tenant
shell pattern) and `dynamic_chatbot.md` (RAG chatbot specifics). Decision: start
with the **admin panel**, not the chatbot itself.

## Context / decisions made

- Two top-level shells: `chatbot/` (per-client chatbot instance, not built
  yet) and `admin/` (control plane, built this session). Naming was
  explicitly chosen as `chatbot/` + `admin/` over the reference project's
  `user_panel/` + `admin_panel/` naming.
- Stack: FastAPI + React (Vite) + Postgres, matching the reference project's
  stack (`D:\nervsparks-projects\ai_agents_dashboard`).
- Admin panel gets exactly 3 pages for now: **Login**, **GCP Projects**,
  **Client-chatbot**.
  - GCP Projects: staff can "Fetch Projects" — discovers GCP projects
    reachable via this backend's ADC/WIF identity (Cloud Resource Manager
    API), then "Import" one into the admin DB.
  - Client-chatbot: pick one of the imported GCP projects, then configure
    that client's chatbot — system prompt, LLM provider/model, OpenAI/Gemini
    keys, RAG toggle. "Setup WIF" provisions a per-client deployer service
    account in that GCP project.
- **Auth**: explicitly chose self-contained JWT auth (bcrypt password hash +
  this backend's own `/api/admin/auth/login`) over the reference project's
  external Nervesparks SSO gateway pattern, because the ask included an
  actual Login page owned by this product, not a dependency on an external
  auth service.
- **WIF**: user confirmed WIF (Workload Identity Federation) is already set
  up on the GCP/org side. The admin backend runs under ADC and impersonates
  a per-client deployer SA (`chatbot-deployer@<project>.iam.gserviceaccount.com`)
  via short-lived credentials — **no service-account key is ever generated,
  stored, or used anywhere**. This mirrors the exact pattern already proven
  out in the reference project (`ai_agents_dashboard/admin_panel/backend/app/service/gcs.py`,
  `cloud_run_service.py`, `routers/deployments.py`).
- Deploy orchestration (the actual Cloud Run create/update call) was
  deliberately **stubbed** (returns `501`) — there's no chatbot user-shell
  Docker image yet to deploy. All the WIF/config plumbing needed to wire it
  up later is in place.

## Research done before building

Read three sources before writing any code:

1. `structure.md` (repo root) — the generic two-shell pattern doc.
2. `dynamic_chatbot.md` (repo root) — RAG-specific extension of that pattern
   (Weaviate multi-tenancy, ingestion pipeline, query pipeline, schema
   additions).
3. `D:\nervsparks-projects\ai_agents_dashboard` — a sibling project implementing
   the same pattern for a different product. Its `admin_panel/backend` was
   NOT just an empty skeleton as first assumed from a truncated directory
   listing — it has a fully working WIF/GCP automation implementation:
   - `app/service/gcs.py` — `_get_deployer_creds()` (impersonated credentials
     via `google.auth.impersonated_credentials`), GCS bucket provisioning.
   - `app/service/cloud_run_service.py` — full Cloud Run deploy/pause/resume/
     delete lifecycle, cross-project Artifact Registry access grants,
     Firestore/Firebase/Identity Platform auto-provisioning, env var
     flattening + chunking for oversized values.
   - `app/routers/gcp_projects.py` — `GET /discover` lists GCP projects
     reachable via ADC (Cloud Resource Manager API v1), excludes already
     registered ones.
   - `app/routers/deployments.py` — `POST /{id}/generate-sa` creates the
     per-client deployer SA, grants it deploy roles, grants the admin
     backend's own SA `roles/iam.serviceAccountTokenCreator` on it (the
     actual WIF impersonation grant).
   - `app/auth.py` — that project's auth uses an **external** Nervesparks SSO
     gateway (`verify_gateway_token`), which is why we explicitly chose
     *not* to copy that part.
   - `docs/cross-project-deployment.md` — explains the "hub project" pattern
     for sharing one Artifact Registry image across many client GCP
     projects; not adopted yet, noted as a future option if this product
     ends up with a shared image hub too.

This is the source the WIF/GCP automation code in `admin/backend` was ported
and adapted from (renamed `zink-deployer` → `chatbot-deployer`, `Client` →
`ClientChatbot`, simplified config shape to chatbot fields instead of
dashboard branding fields).

## What was built

### `admin/backend` (FastAPI, port 8001)

- `app/config.py` — `pydantic-settings` Settings: DB connection, JWT secret/
  algorithm/expiry, `admin_sa_email` (WIF).
- `app/database.py` — sync SQLAlchemy engine/session (`SessionLocal`,
  `get_db` dependency).
- `app/models.py`:
  - `AdminUser` — email + bcrypt password hash.
  - `GcpProject` — registered GCP projects (`project_id`, `project_number`,
    `project_name`).
  - `ClientChatbot` — one row per tenant. `config` JSONB holds
    `system_prompt`, `llm_primary_provider`/`model`, `llm_fallback_provider`/
    `model`, `openai_api_key`, `gemini_api_key`, `rag_enabled`, `rag_top_k`,
    `company_name`, `company_logo_url`, plus a nested `deployment` section
    (service name/region/image URI/status). Also holds `deployer_sa_email`,
    Cloud Run fields, and deployment status columns at the top level
    (mirrors the reference project's `Client` model).
  - `KnowledgeSource` — tracks RAG ingestion status per client (filename,
    source_type, status, chunk_count) — no vector data stored here; that's
    for a future vector store.
- `app/schemas.py` — Pydantic request/response models for all of the above.
- `app/auth.py` — `hash_password`/`verify_password` (bcrypt),
  `create_access_token` (python-jose JWT), `require_admin` FastAPI dependency
  that validates this backend's own JWT (no external SSO).
- `app/service/wif.py` — `get_admin_sa_email()` (env var → Cloud Run metadata
  server → ADC attribute fallback), `get_deployer_creds()` (impersonated
  credentials for a client's deployer SA).
- `app/routers/auth.py` — `POST /api/admin/auth/login`.
- `app/routers/gcp_projects.py` — `GET /api/admin/gcp-projects` (list
  registered), `GET /api/admin/gcp-projects/discover` (ADC-based live
  discovery, excludes already-registered), `POST` (import), `DELETE`.
- `app/routers/clients.py` — CRUD for `ClientChatbot` +
  `PATCH /{id}/config` for partial config updates.
- `app/routers/deployments.py` — `POST /{id}/generate-sa` (creates
  `chatbot-deployer` SA, grants roles, grants this backend's SA impersonation
  rights on it), `GET /{id}/deploy-status`, `POST /{id}/deploy` (stubbed —
  returns 501 until there's an image to deploy).
- `main.py` — wires all routers, CORS for `localhost:5173`/`5174`,
  `GET /api/health`.
- `migrations/versions/0001_initial_schema.py` — Alembic migration creating
  `admin_users`, `gcp_projects`, `client_chatbots`, `knowledge_sources`.
- `scripts/seed_admin.py` — CLI to create the first admin user
  (`python scripts/seed_admin.py <email> <password>`).
- `Dockerfile` — runs `alembic upgrade head` then `uvicorn` on container
  start, so migrations are always applied automatically.
- `.env.example` / `.env` — DB connection + JWT secret + `ADMIN_SA_EMAIL`.

Verified locally: imported the FastAPI app in a throwaway venv and confirmed
all expected routes appear in the OpenAPI schema (`/api/admin/auth/login`,
`/api/admin/gcp-projects[...]`, `/api/admin/clients[...]`, `/api/health`).

### `admin/frontend` (React + Vite + react-router, port 5174)

- `src/lib/api.ts` — typed fetch wrapper (`api.login`, `listGcpProjects`,
  `discoverGcpProjects`, `addGcpProject`, `deleteGcpProject`, `listClients`,
  `createClient`, `updateClientConfig`, `generateSa`), auto-attaches JWT from
  `localStorage`, redirects to `/login` on 401.
- `src/lib/auth.tsx` — `AuthProvider`/`useAuth`/`RequireAuth` — simple
  localStorage-token-based auth context, no external SSO.
- `src/App.tsx` — router: `/login`, `/gcp-projects`, `/client-chatbot`
  (both behind `RequireAuth`), a shared `Layout` with nav + logout.
- `src/pages/LoginPage.tsx` — email/password form, calls
  `api.login`, stores token, redirects to `/gcp-projects`.
- `src/pages/GcpProjectsPage.tsx` — "Fetch Projects" button (calls
  `/discover`), table of discovered-but-not-imported projects with an
  "Import" action, table of registered projects with a "Remove" action.
- `src/pages/ClientChatbotPage.tsx` — left panel: list of client chatbots +
  a "New Client Chatbot" form (name, slug, GCP project dropdown). Right
  panel: selected client's config form — WIF status + "Setup WIF" button,
  company name, system prompt, LLM provider/model + API keys, RAG toggle,
  "Save Configuration".
- `Dockerfile` — multi-stage (Node build → nginx serve), `nginx.conf` with
  SPA fallback.

### Root-level

- `docker-compose.yml` — `postgres` (DB `dynamic_chatbot_admin_panel`),
  `admin-backend` (8001), `admin-frontend` (5174, depends on backend).
- `chatbot/README.md` — placeholder noting what's still to be built there
  (Settings-object-driven FastAPI backend, `/config` endpoint, chat +
  RAG query pipeline, branded React widget, multi-stage Dockerfile).
- `.gitignore` files added for `admin/backend` (`.venv/`, `__pycache__/`,
  `.env`) and `admin/frontend` (`node_modules/`, `dist/`).

## DB naming change (mid-session)

Originally the DB was named `admin_panel` (matching the reference project's
convention) everywhere: `admin/backend/.env`, `.env.example`,
`app/config.py` default, and `docker-compose.yml` (both the `POSTGRES_DB`
env var and the `admin-backend` service's `DB_NAME`). Renamed to
**`dynamic_chatbot_admin_panel`** in all four places to disambiguate from
other projects using the same Postgres instance/host.

Because Postgres only runs its `POSTGRES_DB`-creation logic on a **fresh**
data volume, changing the env var alone doesn't rename an already-initialized
database. Had to:

```bash
docker compose down -v      # drops the old volume (only had 1 test admin user in it)
docker compose up -d --build
docker compose exec admin-backend python scripts/seed_admin.py admin@example.com admin123
```

Verified `GET /api/health` and `POST /api/admin/auth/login` both work
against the recreated DB.

## Current runnable state

From repo root:

```bash
docker compose up -d --build
```

Then log in at `http://localhost:5174` with whatever email/password was
seeded via `scripts/seed_admin.py`. See root `README.md` for the full
step-by-step (kept in sync with this log — if they ever disagree, trust the
README for "how to run it" and this doc for "why it's built this way").

Currently seeded test credentials (local Docker Compose only, not for
anything real): `admin@example.com` / `admin123`.

## Known gaps / next session candidates

1. **`chatbot/` user shell doesn't exist yet.** No FastAPI backend, no React
   widget, no Dockerfile. This blocks the `/deploy` endpoint (currently
   stubbed 501) from ever succeeding — there's no image to point Cloud Run
   at.
2. **Deploy orchestration not ported yet.** The reference project's
   `cloud_run_service.py` (env var flattening, chunking, cross-project
   Artifact Registry auto-grant, `run_v2.ServicesClient` create/update,
   pause/resume/delete) was read and understood but not copied over —
   waiting until there's a real chatbot image to deploy so the port can be
   tested against something real.
3. **No RAG ingestion pipeline.** `KnowledgeSource` table exists but nothing
   writes to it yet — no upload endpoint, no chunking/embedding, no vector
   store chosen/wired up. `dynamic_chatbot.md` proposes Weaviate with native
   multi-tenancy; not yet decided if this project will follow that exact
   choice.
4. **No dev hot-reload.** `admin-backend`/`admin-frontend` are plain Docker
   images (rebuild required after every code change). Fine for a first pass;
   revisit if iteration speed becomes annoying (bind mounts + `--reload` for
   FastAPI, Vite dev server proxy for the frontend).
5. **Local-only secrets.** `.env` has a placeholder JWT secret and no real
   `ADMIN_SA_EMAIL` — fine for local Docker Compose, must be set properly
   before any real deploy.
6. **No tests.** Nothing automated yet beyond the manual `curl` health/login
   checks done in this session.
7. Cross-project Artifact Registry "hub" pattern
   (`docs/cross-project-deployment.md` in the reference repo) was noted but
   not decided on — relevant once there's a shared chatbot image to push
   once and deploy to many client projects.
