import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.database import get_db
from app.models import GcpProject
from app.schemas import GcpProjectCreate, GcpProjectResponse, TokenData

router = APIRouter(prefix="/api/admin/gcp-projects", tags=["gcp-projects"])

GCP_PROJECTS_URL = "https://cloudresourcemanager.googleapis.com/v1/projects"


def _fetch_gcp_projects(authed) -> list[dict]:
    projects: list[dict] = []
    page_token = None
    while True:
        params = {"pageSize": 500}
        if page_token:
            params["pageToken"] = page_token
        resp = authed.get(GCP_PROJECTS_URL, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        projects.extend(data.get("projects", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return projects


@router.get("", response_model=list[GcpProjectResponse])
def list_gcp_projects(db: Session = Depends(get_db), _: TokenData = Depends(require_admin)):
    result = db.execute(select(GcpProject).order_by(GcpProject.created_at.desc()))
    return result.scalars().all()


@router.get("/discover")
def discover_gcp_projects(db: Session = Depends(get_db), _: TokenData = Depends(require_admin)):
    """List GCP projects accessible to this backend's ADC identity, excluding
    ones already registered. Powers the 'Fetch Projects' button."""
    try:
        import google.auth
        import google.auth.transport.requests

        creds, _c = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        authed = google.auth.transport.requests.AuthorizedSession(creds)

        try:
            projects = _fetch_gcp_projects(authed)
        except Exception as first_exc:
            quota_project_id = getattr(creds, "quota_project_id", None)
            if not quota_project_id or not hasattr(creds, "with_quota_project"):
                raise
            try:
                retry_creds = creds.with_quota_project(None)
                retry_authed = google.auth.transport.requests.AuthorizedSession(retry_creds)
                projects = _fetch_gcp_projects(retry_authed)
            except Exception as retry_exc:
                raise RuntimeError(
                    f"Google rejected project discovery using ADC quota project "
                    f"'{quota_project_id}' ({first_exc}); retry without quota project "
                    f"also failed ({retry_exc})."
                ) from retry_exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Could not fetch GCP projects: {exc}")

    registered_ids = set(db.execute(select(GcpProject.project_id)).scalars().all())

    result = []
    for p in projects:
        if p.get("lifecycleState") != "ACTIVE":
            continue
        pid = p.get("projectId", "")
        if not pid or pid in registered_ids:
            continue
        result.append({
            "project_id": pid,
            "project_name": p.get("name", pid),
            "project_number": str(p.get("projectNumber", "")),
        })
    result.sort(key=lambda x: x["project_name"].lower())
    return result


@router.post("", response_model=GcpProjectResponse, status_code=status.HTTP_201_CREATED)
def create_gcp_project(
    body: GcpProjectCreate, db: Session = Depends(get_db), _: TokenData = Depends(require_admin)
):
    existing = db.execute(select(GcpProject).where(GcpProject.project_id == body.project_id))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="project_id already exists")

    project = GcpProject(
        project_name=body.project_name,
        project_id=body.project_id,
        project_number=body.project_number,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_gcp_project(project_id: uuid.UUID, db: Session = Depends(get_db), _: TokenData = Depends(require_admin)):
    project = db.get(GcpProject, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="GCP project not found")
    db.delete(project)
    db.commit()
