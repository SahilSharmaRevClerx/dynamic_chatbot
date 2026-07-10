# Dynamic Chatbot Platform

White-labeled, RAG-powered chatbot platform. Each client gets their own
branded chatbot instance, deployed via GCP (Cloud Run) and configured
entirely from a central admin panel — no code changes, no per-client forks.

See [`structure.md`](structure.md) for the generic multi-tenant shell pattern
and [`dynamic_chatbot.md`](dynamic_chatbot.md) for how it's adapted for this
product (RAG, knowledge ingestion). See [`docs/session1.md`](docs/session1.md)
for a full log of what's been built so far and why.

## Repo layout

```
admin/                 # Control plane — internal staff use this
  backend/             # FastAPI + Postgres, port 8001
  frontend/            # React + Vite, port 5174
chatbot/                # User shell (the actual chatbot clients use) — not built yet
docs/                   # Session logs / decision history
structure.md            # Generic multi-tenant shell architecture pattern
dynamic_chatbot.md      # RAG-specific architecture extending the pattern
docker-compose.yml      # Postgres + admin backend + admin frontend
```

## Prerequisites

- Docker Desktop (with Compose v2) — everything runs in containers, no local
  Python/Node install required.
- A GCP project + Workload Identity Federation (WIF) already set up if you
  want "Fetch Projects" and "Setup WIF" to work against real GCP — not
  required just to browse the admin panel UI.

## Running the admin panel

1. Copy the backend env file if it doesn't exist yet:

   ```bash
   cd admin/backend
   cp .env.example .env
   ```

   Defaults work for local Docker Compose as-is. Only edit `.env` if you're
   pointing at a different DB or need `ADMIN_SA_EMAIL` for real WIF calls.

2. From the repo root, build and start everything:

   ```bash
   docker compose up -d --build
   ```

   This starts three containers:
   - `postgres` — Postgres 15, DB name `dynamic_chatbot_admin_panel`
   - `admin-backend` — FastAPI on `http://localhost:8001` (runs Alembic
     migrations automatically on startup)
   - `admin-frontend` — React app on `http://localhost:5174`

3. Create the first admin login (only needed once per fresh DB/volume):

   ```bash
   docker compose exec admin-backend python scripts/seed_admin.py <email> <password>
   ```

4. Open the admin panel: **http://localhost:5174**

   Log in with the email/password from step 3. You'll land on the GCP
   Projects page.

### Verifying it's healthy

```bash
curl http://localhost:8001/api/health
# {"status":"ok"}

curl -X POST http://localhost:8001/api/admin/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"<email>","password":"<password>"}'
# should return an access_token
```

### Common operations

```bash
docker compose logs admin-backend --tail 50    # backend logs
docker compose logs admin-frontend --tail 50   # frontend/nginx logs
docker compose down                            # stop everything, keep DB data
docker compose down -v                         # stop everything, WIPE DB data
docker compose up -d --build                   # rebuild after code changes
```

If you change backend code, `admin-backend` needs a rebuild (`--build`) since
it's a plain Docker image, not a bind-mount dev server. There's currently no
hot-reload dev mode configured — see `docs/session1.md` for what's still
outstanding.

## What's built vs. what's next

**Built:** admin backend (auth, GCP project discovery/import, client-chatbot
CRUD + config, WIF/deployer-SA setup), admin frontend (Login, GCP Projects,
Client Chatbot pages), Postgres schema + migrations.

**Not built yet:** the `chatbot/` user shell itself, the actual Cloud Run
deploy call (stubbed as `501 Not Implemented` — WIF plumbing is ready, the
deploy target image doesn't exist yet), RAG ingestion pipeline.

Full context and decisions: [`docs/session1.md`](docs/session1.md).
