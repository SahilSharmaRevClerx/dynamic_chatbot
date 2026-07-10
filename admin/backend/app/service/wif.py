"""Workload Identity Federation helpers.

The admin backend runs under ADC (a WIF credential config, or the Cloud Run
metadata server when deployed). To act inside a *client's* GCP project it
impersonates a per-client deployer service account via short-lived
credentials — no service-account key is ever generated, stored, or used.
"""
import logging

logger = logging.getLogger(__name__)


def get_admin_sa_email() -> str:
    """Resolve this admin backend's own SA email (used to grant it token-creator
    rights on each client's deployer SA). Priority: env var → Cloud Run metadata
    server → ADC service_account_email attribute. Empty string if all fail."""
    from app.config import settings

    if settings.admin_sa_email:
        return settings.admin_sa_email.strip()
    try:
        import urllib.request

        req = urllib.request.Request(
            "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/email",
            headers={"Metadata-Flavor": "Google"},
        )
        with urllib.request.urlopen(req, timeout=2) as resp:
            return resp.read().decode().strip()
    except Exception:
        pass
    try:
        import google.auth

        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        return getattr(creds, "service_account_email", "") or ""
    except Exception:
        pass
    return ""


def get_deployer_creds(deployer_sa_email: str):
    """Return short-lived impersonated credentials for a client's deployer SA."""
    import google.auth
    from google.auth import impersonated_credentials

    source_creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    return impersonated_credentials.Credentials(
        source_credentials=source_creds,
        target_principal=deployer_sa_email,
        target_scopes=["https://www.googleapis.com/auth/cloud-platform"],
        lifetime=3600,
    )
