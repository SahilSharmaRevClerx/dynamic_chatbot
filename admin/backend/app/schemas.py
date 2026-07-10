import re
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

# --- Auth ---


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    user_id: str
    email: str


# --- GCP Projects ---


class GcpProjectCreate(BaseModel):
    project_name: str
    project_id: str
    project_number: str

    @field_validator("project_id")
    @classmethod
    def validate_project_id(cls, v: str) -> str:
        if not re.match(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$", v):
            raise ValueError("project_id must use lowercase letters, digits, and hyphens")
        return v


class GcpProjectResponse(BaseModel):
    id: uuid.UUID
    project_name: str
    project_id: str
    project_number: str
    created_at: datetime


# --- Client Chatbot ---

DeployStatus = Literal[
    "not_deployed", "deploying", "deployed", "pausing", "paused",
    "resuming", "deleting", "deleted", "failed",
]


class ChatbotConfigPayload(BaseModel):
    system_prompt: str = ""
    llm_primary_provider: str = "openai"
    llm_primary_model: str = "gpt-4o-mini"
    llm_fallback_provider: str = "gemini"
    llm_fallback_model: str = "gemini-2.0-flash"
    openai_api_key: str = ""
    gemini_api_key: str = ""
    rag_enabled: bool = False
    rag_top_k: int = 5
    company_name: str = ""
    company_logo_url: str = ""


class ChatbotConfigUpdate(BaseModel):
    system_prompt: str | None = None
    llm_primary_provider: str | None = None
    llm_primary_model: str | None = None
    llm_fallback_provider: str | None = None
    llm_fallback_model: str | None = None
    openai_api_key: str | None = None
    gemini_api_key: str | None = None
    rag_enabled: bool | None = None
    rag_top_k: int | None = None
    company_name: str | None = None
    company_logo_url: str | None = None


class ClientChatbotCreate(BaseModel):
    client_name: str
    client_id: str
    gcp_project_id: uuid.UUID | None = None

    @field_validator("client_id")
    @classmethod
    def validate_client_id(cls, v: str) -> str:
        if not re.match(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$", v):
            raise ValueError("client_id must use lowercase letters, digits, and hyphens")
        return v


class ClientChatbotResponse(BaseModel):
    id: uuid.UUID
    client_name: str
    client_id: str
    gcp_project_id: uuid.UUID | None
    config: dict[str, Any]
    deployer_sa_email: str | None = None
    service_url: str | None = None
    deployment_status: DeployStatus | None = None
    deployment_error: str | None = None
    created_at: datetime


class GenerateSaResponse(BaseModel):
    message: str
    sa_email: str


class DeployRequest(BaseModel):
    image_uri: str = ""


class DeployStatusResponse(BaseModel):
    client_row_id: str
    deployment_status: str | None = None
    service_url: str | None = None
    last_deployed_at: datetime | None = None
    deployer_sa_email: str | None = None
    deployment_error: str | None = None
