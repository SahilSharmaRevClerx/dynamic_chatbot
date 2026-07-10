"""Initial schema

Revision ID: 0001
Revises:
Create Date: 2026-07-10
"""
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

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


def upgrade() -> None:
    op.create_table(
        "admin_users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.String(255), unique=True, nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_table(
        "gcp_projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("project_name", sa.String(255), nullable=False),
        sa.Column("project_id", sa.String(128), unique=True, nullable=False),
        sa.Column("project_number", sa.String(32), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_table(
        "client_chatbots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("client_name", sa.String(255), nullable=False),
        sa.Column("client_id", sa.String(128), unique=True, nullable=False),
        sa.Column(
            "gcp_project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("gcp_projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text(f"'{json.dumps(DEFAULT_CHATBOT_CONFIG)}'::jsonb"),
        ),
        sa.Column("deployer_sa_email", sa.String(255), nullable=True),
        sa.Column("cloud_run_service_name", sa.String(255), nullable=True),
        sa.Column("cloud_run_region", sa.String(128), nullable=True, server_default=sa.text("'us-central1'")),
        sa.Column("cloud_run_image_uri", sa.String(512), nullable=True),
        sa.Column("service_url", sa.String(512), nullable=True),
        sa.Column("deployment_status", sa.String(64), nullable=True),
        sa.Column("last_deployed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("deployment_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
    )

    op.create_table(
        "knowledge_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "client_chatbot_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("client_chatbots.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(512), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="pdf"),
        sa.Column("status", sa.String(32), nullable=False, server_default="processing"),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("uploaded_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("indexed_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("knowledge_sources")
    op.drop_table("client_chatbots")
    op.drop_table("gcp_projects")
    op.drop_table("admin_users")
