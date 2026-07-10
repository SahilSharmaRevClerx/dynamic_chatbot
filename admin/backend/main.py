# ─────────────────────────────────────────────────────────────────────────────
# admin/backend — Entry Point
#
# Control-plane API for staff: tenant CRUD, GCP project discovery/linking, WIF
# setup, and chatbot config (system prompt, LLM keys, RAG). Owns the Postgres
# DB and all Alembic migrations. Runs on port 8001.
# ─────────────────────────────────────────────────────────────────────────────
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import auth, clients, deployments, gcp_projects

app = FastAPI(title="Admin Panel API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5174", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(gcp_projects.router)
app.include_router(clients.router)
app.include_router(deployments.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
