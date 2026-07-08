# Multi-Tenant Shell Architecture (reusable pattern)

This document describes the **generic architecture pattern** used in this repo,
not this project's specific business logic. It's written so the same shape can
be reused to bootstrap a new multi-tenant, white-labeled product.

The core idea: **two independent shells**, one deployed once per tenant as a
config-driven Docker image, the other a single control-plane app that
provisions and configures those per-tenant deployments.

---

## 1. The two shells

| | **User Shell** (a.k.a. `user_panel`) | **Admin Shell** (a.k.a. `admin_panel`) |
|---|---|---|
| Purpose | The actual product a tenant's end-users use | Internal console for staff to create/configure/deploy tenants |
| Deployed | **Once per tenant**, as its own container/service | **Once, globally** (single control plane for all tenants) |
| Owns data? | No persistent config DB — reads its identity/branding from env vars injected at deploy time. May own its own runtime data store (e.g. Firestore/Postgres) for actual product data (users, sessions, content). | Yes — owns the system-of-record DB (e.g. Postgres) with tables for tenants/clients, their config, deployment history |
| Config source of truth | Environment variables, injected at container start | Database rows, edited through the admin UI |
| Who talks to whom | Never talks back to the admin shell's DB at runtime | Talks to cloud infra (Cloud Run / ECS / etc.) to create or update the user shell's deployment |

**Key invariant:** the user shell is *stateless with respect to configuration*.
It never queries the admin shell's database at runtime to find out its own
branding/theme/features. All of that is baked in as env vars at deploy time.
This is what makes it safe to deploy the exact same Docker image for every
tenant — only the env vars differ.

```
                    ┌─────────────────────────┐
                    │      Admin Shell          │
                    │  (single control plane)   │
                    │                            │
                    │  Frontend (React/Vite)     │
                    │  Backend  (FastAPI + DB)   │
                    │  - clients / tenants table │
                    │  - config table (per tenant)│
                    │  - deployments table       │
                    └───────────┬────────────────┘
                                │
                                │ calls cloud deploy API
                                │ (e.g. Cloud Run Admin API)
                                │ injects config as env vars
                                ▼
        ┌───────────────────────────────────────────────────┐
        │        User Shell — ONE deployed instance          │
        │        PER TENANT, same image, different env       │
        │                                                     │
        │   ┌───────────────┐        ┌───────────────────┐   │
        │   │ nginx (static) │◄──────►│ backend (FastAPI)  │   │
        │   │ React build    │  /api  │ - reads env vars   │   │
        │   └───────────────┘  proxy │ - owns its own      │   │
        │                             │   runtime data store│   │
        │                             └───────────────────┘   │
        └───────────────────────────────────────────────────┘
              (repeat this whole box once per tenant)
```

---

## 2. User Shell — single-container deployable unit

The user shell is built as **one Docker image containing both frontend and
backend**, so a single container can be deployed per tenant with no
inter-service networking required.

### Build (multi-stage Dockerfile)

1. **Stage 1 — frontend build**: `node:alpine`, `npm install && npm run build`.
   The frontend calls its own API via a **relative path** (e.g. `/api`), never
   a hardcoded host — this is what allows one image to work for every tenant
   domain.
2. **Stage 2 — runtime**: `python:slim` (or equivalent) base +
   `nginx` + `supervisor`.
   - Backend source copied in, dependencies installed.
   - Built frontend static assets copied into nginx's document root.
   - `nginx.conf`: serves static files, reverse-proxies `/api/*` to the
     backend process on localhost, SPA fallback (`try_files ... /index.html`).
   - `supervisord.conf`: runs **both** the app server (gunicorn/uvicorn) and
     nginx as sibling processes inside the one container.
   - `docker-entrypoint.sh`: runtime bootstrap script that runs before
     supervisor starts — e.g. rewriting the nginx listen port to match the
     platform's injected `$PORT`, or stamping a tenant identifier into
     `index.html`.

### Runtime configuration contract

- All per-tenant values (branding, theme, feature flags, layout options,
  external service credentials) are declared as a typed **Settings** object
  (e.g. `pydantic-settings BaseSettings`) with:
  - one field + env-var alias per config value
  - safe defaults so local dev works with zero env vars set
  - JSON-string fields for lists/objects (parsed via a validator)
  - an optional **chunking convention** for values that might exceed a
    platform's per-env-var size limit: `KEY__0`, `KEY__1`, ... reassembled at
    startup — needed because some platforms cap individual env var length.
- The backend exposes a `GET /config`-style endpoint so the frontend fetches
  its own branding/feature config at runtime rather than baking it into the
  JS bundle — keeps the frontend build tenant-agnostic too.
- A **preview/local mode** flag lets developers run the shell against the
  admin shell's DB directly (fetching one tenant's config by slug) instead of
  requiring a real deploy — useful for iterating on shell UI without cutting
  a cloud deployment each time.

### What the user shell must NOT do

- Must not read the admin shell's database at runtime.
- Must not hardcode any tenant-specific value in source or build output.
- Should treat its own runtime data (accounts, sessions, generated content)
  as a separate concern from deploy-time config — different store, different
  lifecycle.

---

## 3. Admin Shell — control plane

Single deployment, used by internal staff only.

### Responsibilities

1. **CRUD for tenants** — create/edit/delete tenant records and their
   branding/config (colors, logos, copy, feature toggles, layout).
2. **Deployment orchestration** — a service module wraps the cloud provider's
   deploy API (e.g. Cloud Run Admin API) to create or update the user shell's
   deployed instance for a given tenant:
   - flattens the tenant's nested config into the flat `ENV_KEY → config_key`
     map the user shell's Settings object expects
   - applies the env-var chunking convention for oversized values
   - writes deployment status/history back to its own DB (own table, not
     shared with the user shell)
   - runs the actual deploy call in a background thread/job so the API
     request returns immediately
3. **Auth** — admin-only login, separate from the user shell's end-user auth.
   Own JWT/session, rejects non-admin roles.
4. **Migrations** — the admin shell's backend is the *only* service that owns
   schema migrations. The user shell never migrates a shared DB because it
   doesn't have one.

### Suggested schema shape (generic)

- `tenants` (or `clients`) — identity: id, slug, display name, status
- `tenant_config` — one row (or nested JSON column) per tenant: theme/branding
  fields, feature flags, layout options — this is the exact set of fields
  mirrored by the user shell's Settings/env-var map
- `deployments` — history of deploy attempts per tenant: target platform,
  revision, status, timestamps, error message if failed
- `gcp_projects` / `cloud_targets` (if multi-project) — which cloud
  project/account a given tenant deploys into, credentials reference

---

## 4. End-to-end flow: onboarding a new tenant

1. Staff creates a tenant record in the Admin Shell UI and fills in
   branding/config fields (colors, logo, feature toggles, etc.) — persisted
   to the admin DB.
2. Staff clicks "Deploy". Admin backend:
   - flattens tenant config → env var map
   - chunks any oversized values
   - calls the cloud deploy API to create/update a service, passing the env
     vars and the **shared generic Docker image**
   - polls/records deployment status
3. Cloud platform starts a fresh container of the generic image with this
   tenant's env vars. `docker-entrypoint.sh` runs, supervisor starts nginx +
   backend.
4. Backend's Settings object reads the injected env vars, becomes this
   tenant's live configuration.
5. Frontend loads, calls `GET /config` on its own backend, renders itself
   according to what comes back — no rebuild, no redeploy of code, just env
   vars differ.
6. To update a tenant's branding later: edit the config row in the admin
   shell, redeploy the *same* image with new env vars — no code change.

---

## 5. Why this pattern is reusable

- **One codebase, N tenants** — the user shell's Docker image is identical
  across every tenant; differences live entirely in env vars.
  This eliminates per-tenant branches/forks.
- **Clean separation of control plane vs. data plane** — the admin shell is
  the only place with a persistent config DB; user shells are disposable and
  reproducible from (image + env vars) alone.
- **Cloud-agnostic shape** — swap the Cloud Run Admin API wrapper for
  ECS/Fargate, Azure Container Apps, Fly.io, etc. — the rest of the pattern
  (flatten config → env vars → deploy generic image) holds.
- **Local dev parity** — because config is just env vars with defaults, a
  developer runs the exact same image/code locally without any tenant
  provisioning step.

When starting a new project from this pattern, copy this document first and
fill in the concrete field list for `tenant_config` / the Settings object —
that field list is the actual "schema" this doc refers to.
