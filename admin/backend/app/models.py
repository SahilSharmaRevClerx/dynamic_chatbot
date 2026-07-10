import copy
import json
import uuid

from sqlalchemy import ForeignKey, String, Text, TIMESTAMP, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

TIMESTAMPTZ = TIMESTAMP(timezone=True)

# One client-chatbot's full runtime configuration — flattened to env vars at
# deploy time. Knowledge (RAG) itself is not stored here; only ingestion status
# (see KnowledgeSource) — the vectors live in the vector store, keyed by tenant.
DEFAULT_CHATBOT_CONFIG = {
    "system_prompt": "",
    "llm_primary_provider": "openai",
    "llm_primary_model": "gpt-4o-mini",
    "llm_fallback_provider": "gemini",
    "llm_fallback_model": "gemini-2.0-flash",
    "openai_api_key": "",
    "gemini_api_key": "",
    "rag_enabled": False,
    "rag_top_k": 5,
    "company_name": "",
    "company_logo_url": "",
    "deployment": {
        "service_name": "",
        "region": "us-central1",
        "container_image_uri": "",
        "deploy_status": "not_deployed",
        "deployed_url": None,
        "last_deployed_at": None,
    },
}


def make_default_chatbot_config() -> dict:
    return copy.deepcopy(DEFAULT_CHATBOT_CONFIG)


class AdminUser(Base):
    """An admin-panel staff account. Self-contained auth — no external SSO."""

    __tablename__ = "admin_users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[str] = mapped_column(TIMESTAMPTZ, server_default=text("now()"))


class GcpProject(Base):
    """A GCP project registered in the admin panel, either discovered via ADC
    ('Fetch Projects') or added manually."""

    __tablename__ = "gcp_projects"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    project_name: Mapped[str] = mapped_column(String(255), nullable=False)
    project_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    project_number: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[str] = mapped_column(TIMESTAMPTZ, server_default=text("now()"))


class ClientChatbot(Base):
    """A tenant's chatbot instance. Links to the GCP project it deploys into and
    holds the full chatbot config (system prompt, LLM keys, RAG settings)."""

    __tablename__ = "client_chatbots"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    client_name: Mapped[str] = mapped_column(String(255), nullable=False)
    client_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)

    gcp_project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("gcp_projects.id", ondelete="SET NULL"),
        nullable=True,
    )

    config: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=make_default_chatbot_config,
        server_default=text(f"'{json.dumps(DEFAULT_CHATBOT_CONFIG)}'::jsonb"),
    )

    # WIF: short-lived impersonation target for this client's GCP project.
    # No key ever stored — only the SA email.
    deployer_sa_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cloud_run_service_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cloud_run_region: Mapped[str | None] = mapped_column(
        String(128), nullable=True, server_default=text("'us-central1'")
    )
    cloud_run_image_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    service_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    deployment_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_deployed_at: Mapped[str | None] = mapped_column(TIMESTAMPTZ, nullable=True)
    deployment_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[str] = mapped_column(TIMESTAMPTZ, server_default=text("now()"))


class KnowledgeSource(Base):
    """A RAG knowledge source (doc/url) uploaded for a client chatbot. Tracks
    ingestion status only — the actual vectors live in the vector store."""

    __tablename__ = "knowledge_sources"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    client_chatbot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("client_chatbots.id", ondelete="CASCADE"),
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="pdf")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="processing")
    chunk_count: Mapped[int] = mapped_column(nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[str] = mapped_column(TIMESTAMPTZ, server_default=text("now()"))
    indexed_at: Mapped[str | None] = mapped_column(TIMESTAMPTZ, nullable=True)
