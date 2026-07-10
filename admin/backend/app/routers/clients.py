import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.database import get_db
from app.models import ClientChatbot, GcpProject
from app.schemas import (
    ChatbotConfigUpdate,
    ClientChatbotCreate,
    ClientChatbotResponse,
    TokenData,
)

router = APIRouter(prefix="/api/admin/clients", tags=["clients"])


def _get_client_or_404(client_id: uuid.UUID, db: Session) -> ClientChatbot:
    client = db.get(ClientChatbot, client_id)
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client chatbot not found")
    return client


@router.get("", response_model=list[ClientChatbotResponse])
def list_clients(db: Session = Depends(get_db), _: TokenData = Depends(require_admin)):
    result = db.execute(select(ClientChatbot).order_by(ClientChatbot.created_at.desc()))
    return result.scalars().all()


@router.post("", response_model=ClientChatbotResponse, status_code=status.HTTP_201_CREATED)
def create_client(
    body: ClientChatbotCreate, db: Session = Depends(get_db), _: TokenData = Depends(require_admin)
):
    existing = db.execute(
        select(ClientChatbot).where(ClientChatbot.client_id == body.client_id)
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="client_id already exists")

    if body.gcp_project_id and not db.get(GcpProject, body.gcp_project_id):
        raise HTTPException(status_code=400, detail="gcp_project_id does not reference a known GCP project")

    client = ClientChatbot(
        client_name=body.client_name,
        client_id=body.client_id,
        gcp_project_id=body.gcp_project_id,
    )
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


@router.get("/{client_id}", response_model=ClientChatbotResponse)
def get_client(client_id: uuid.UUID, db: Session = Depends(get_db), _: TokenData = Depends(require_admin)):
    return _get_client_or_404(client_id, db)


@router.patch("/{client_id}/config", response_model=ClientChatbotResponse)
def update_config(
    client_id: uuid.UUID,
    body: ChatbotConfigUpdate,
    db: Session = Depends(get_db),
    _: TokenData = Depends(require_admin),
):
    """Partial update of the chatbot config (system prompt, LLM keys, RAG settings)."""
    client = _get_client_or_404(client_id, db)
    config = dict(client.config or {})
    updates = body.model_dump(exclude_none=True)
    config.update(updates)
    client.config = config
    db.commit()
    db.refresh(client)
    return client


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_client(client_id: uuid.UUID, db: Session = Depends(get_db), _: TokenData = Depends(require_admin)):
    client = _get_client_or_404(client_id, db)
    db.delete(client)
    db.commit()
