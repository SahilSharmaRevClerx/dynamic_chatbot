"""WIF setup + Cloud Run deployment routes, nested under /api/admin/clients/{id}.

The admin backend impersonates each client's `chatbot-deployer` service account
via short-lived ADC-derived credentials. No SA key is ever stored — only the
SA email (`deployer_sa_email`).
"""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.database import get_db
from app.models import ClientChatbot, GcpProject
from app.schemas import DeployRequest, DeployStatusResponse, GenerateSaResponse, TokenData

router = APIRouter(prefix="/api/admin/clients", tags=["deployments"])
logger = logging.getLogger(__name__)


def _get_client_or_404(client_id: uuid.UUID, db: Session) -> ClientChatbot:
    client = db.get(ClientChatbot, client_id)
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client chatbot not found")
    return client


def _resolve_target_project_id(client: ClientChatbot, db: Session) -> str:
    if client.gcp_project_id:
        proj = db.get(GcpProject, client.gcp_project_id)
        if proj:
            return proj.project_id
    return ""


@router.post("/{client_id}/generate-sa", response_model=GenerateSaResponse)
def generate_sa_credentials(
    client_id: uuid.UUID, db: Session = Depends(get_db), _: TokenData = Depends(require_admin)
):
    """Create a `chatbot-deployer` SA on the target project, grant it the roles
    needed to deploy Cloud Run, and grant this admin backend's own SA
    impersonation rights on it (WIF) — no key ever stored."""
    client = _get_client_or_404(client_id, db)

    target_project_id = _resolve_target_project_id(client, db)
    if not target_project_id:
        raise HTTPException(status_code=400, detail="Link a GCP project to this client first.")

    try:
        import google.auth
        import google.auth.transport.requests

        SA_ACCOUNT_ID = "chatbot-deployer"
        SA_ROLES = [
            "roles/run.admin",
            "roles/iam.serviceAccountUser",
            "roles/storage.admin",
            "roles/artifactregistry.reader",
            "roles/secretmanager.admin",
            "roles/serviceusage.serviceUsageAdmin",
        ]
        REQUIRED_APIS = [
            "run.googleapis.com",
            "iam.googleapis.com",
            "artifactregistry.googleapis.com",
            "storage.googleapis.com",
            "secretmanager.googleapis.com",
            "cloudresourcemanager.googleapis.com",
        ]

        creds, _c = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        sess = google.auth.transport.requests.AuthorizedSession(creds)

        proj_resp = sess.get(
            f"https://cloudresourcemanager.googleapis.com/v1/projects/{target_project_id}", timeout=15
        )
        proj_resp.raise_for_status()

        enable_resp = sess.post(
            f"https://serviceusage.googleapis.com/v1/projects/{target_project_id}/services:batchEnable",
            json={"serviceIds": REQUIRED_APIS},
            timeout=30,
        )
        if not enable_resp.ok:
            logger.warning(
                "API batch-enable returned %s for %s: %s",
                enable_resp.status_code, target_project_id, enable_resp.text[:300],
            )

        sa_email = f"{SA_ACCOUNT_ID}@{target_project_id}.iam.gserviceaccount.com"

        create_resp = sess.post(
            f"https://iam.googleapis.com/v1/projects/{target_project_id}/serviceAccounts",
            json={"accountId": SA_ACCOUNT_ID, "serviceAccount": {"displayName": "Chatbot Deployer"}},
            timeout=20,
        )
        if not create_resp.ok and create_resp.status_code != 409:
            detail = create_resp.json().get("error", {}).get("message", create_resp.text)
            raise RuntimeError(f"Create SA failed ({create_resp.status_code}): {detail}")

        policy_resp = sess.post(
            f"https://cloudresourcemanager.googleapis.com/v1/projects/{target_project_id}:getIamPolicy",
            json={},
            timeout=20,
        )
        policy_resp.raise_for_status()
        policy = policy_resp.json()

        bindings = policy.setdefault("bindings", [])
        sa_member = f"serviceAccount:{sa_email}"
        for role in SA_ROLES:
            binding = next((b for b in bindings if b["role"] == role), None)
            if binding is None:
                bindings.append({"role": role, "members": [sa_member]})
            elif sa_member not in binding["members"]:
                binding["members"].append(sa_member)

        set_resp = sess.post(
            f"https://cloudresourcemanager.googleapis.com/v1/projects/{target_project_id}:setIamPolicy",
            json={"policy": policy},
            timeout=20,
        )
        set_resp.raise_for_status()

        # Grant this admin backend's own SA impersonation rights on the deployer SA.
        from app.service.wif import get_admin_sa_email

        admin_sa = get_admin_sa_email()
        if admin_sa:
            prefix = "serviceAccount" if admin_sa.endswith(".iam.gserviceaccount.com") else "user"
            token_creator_member = f"{prefix}:{admin_sa}"
            tc_role = "roles/iam.serviceAccountTokenCreator"
            sa_iam_resp = sess.post(
                f"https://iam.googleapis.com/v1/projects/{target_project_id}/serviceAccounts/{sa_email}:getIamPolicy",
                json={},
                timeout=15,
            )
            if sa_iam_resp.ok:
                sa_policy = sa_iam_resp.json()
                sa_bindings = sa_policy.setdefault("bindings", [])
                tc_b = next((b for b in sa_bindings if b["role"] == tc_role), None)
                if tc_b is None:
                    sa_bindings.append({"role": tc_role, "members": [token_creator_member]})
                elif token_creator_member not in tc_b["members"]:
                    tc_b["members"].append(token_creator_member)
                set_sa_resp = sess.post(
                    f"https://iam.googleapis.com/v1/projects/{target_project_id}/serviceAccounts/{sa_email}:setIamPolicy",
                    json={"policy": sa_policy},
                    timeout=15,
                )
                if not set_sa_resp.ok:
                    logger.warning("Could not grant impersonation: %s", set_sa_resp.text[:200])
            else:
                logger.warning("Could not fetch SA IAM policy: %s", sa_iam_resp.text[:200])
        else:
            logger.warning(
                "Could not determine this backend's own SA email — set ADMIN_SA_EMAIL env var. "
                "Impersonation not granted; deployments will fail until this is set."
            )

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Failed to generate deployer SA: {exc}"
        ) from exc

    client.deployer_sa_email = sa_email
    db.commit()

    return GenerateSaResponse(
        message="Deployer SA created and linked. Required GCP APIs are being enabled — "
        "wait 1-2 minutes before deploying.",
        sa_email=sa_email,
    )


@router.get("/{client_id}/deploy-status", response_model=DeployStatusResponse)
def deploy_status(client_id: uuid.UUID, db: Session = Depends(get_db), _: TokenData = Depends(require_admin)):
    client = _get_client_or_404(client_id, db)
    return DeployStatusResponse(
        client_row_id=str(client.id),
        deployment_status=client.deployment_status,
        service_url=client.service_url,
        last_deployed_at=client.last_deployed_at,
        deployer_sa_email=client.deployer_sa_email,
        deployment_error=client.deployment_error,
    )


@router.post("/{client_id}/deploy", status_code=status.HTTP_202_ACCEPTED)
def deploy(
    client_id: uuid.UUID,
    payload: DeployRequest,
    db: Session = Depends(get_db),
    _: TokenData = Depends(require_admin),
):
    """Deploy orchestration stub — wires the WIF/config plumbing; the actual
    Cloud Run create/update call (ported from the reference project's
    cloud_run_service.py) is a follow-up once the chatbot user-shell image exists."""
    client = _get_client_or_404(client_id, db)

    if not client.deployer_sa_email:
        raise HTTPException(status_code=400, detail="No deployer service account linked. Run 'Setup WIF' first.")

    target_project_id = _resolve_target_project_id(client, db)
    if not target_project_id:
        raise HTTPException(status_code=400, detail="Cannot determine target GCP project.")

    raise HTTPException(
        status_code=501,
        detail="Deploy not implemented yet — chatbot user-shell image is not built. "
        "WIF setup and config are ready; deploy orchestration is a follow-up task.",
    )
