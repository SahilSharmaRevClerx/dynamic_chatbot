# Chatbot (User Shell) — placeholder

Not yet built. See `dynamic_chatbot.md` for the intended architecture: one
Docker image (frontend + FastAPI backend), deployed per client via the admin
panel's Cloud Run automation, configured entirely through env vars injected
at deploy time (system prompt, LLM keys, RAG settings) — no per-client code
changes, no rebuild.

Backlog for this shell:
- FastAPI backend reading a `Settings` object from env vars (mirrors
  `admin/backend/app/models.py::ClientChatbot.config`).
- `GET /config` endpoint so the frontend fetches branding at runtime.
- Chat endpoint: embed query -> retrieve from vector store (tenant-scoped) ->
  assemble prompt -> call primary LLM -> fallback on failure.
- React chat widget, branded via `/config`.
- Multi-stage Dockerfile (nginx + backend via supervisor), single container
  per client.
