from api.core.logging_config import setup_logging
from api.core.settings import FederatedCatalogSettings
from api.services.app.fc_credential_service import ParticipantContextMissing, fc_credential_service
from api.services.helper import require_admin_token
from fastapi import APIRouter, Depends, HTTPException
import httpx

logger = setup_logging()
router = APIRouter(prefix="/fc", tags=["Federated Catalog"])


@router.get(
    "/targets",
    summary="List all target nodes registered in the Federated Catalog (admin)",
)
async def list_fc_targets(token: str = Depends(require_admin_token)):
    """
    Proxy GET /v1/targets from the Federated Catalog and return the list of
    registered target nodes. Used by the admin portal to display FC status
    per participant.
    """
    url = f"{FederatedCatalogSettings.targets_url}/v1/targets"
    headers = {
        "x-api-key": FederatedCatalogSettings.api_key,
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(url, headers=headers)
        if r.status_code == 204 or not r.text:
            return []
        if r.status_code not in (200, 201):
            raise HTTPException(status_code=502, detail=f"FC returned {r.status_code}: {r.text}")
        return r.json()
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail=f"Could not reach Federated Catalog: {exc}")


@router.get(
    "/credentials",
    summary="List the Federated Catalog's own credentials in its Identity Hub (admin)",
)
async def list_fc_credentials(token: str = Depends(require_admin_token)):
    """The VCs the catalog presents when crawling connectors."""
    try:
        return await fc_credential_service.list_credentials()
    except ParticipantContextMissing as exc:
        raise HTTPException(status_code=404, detail=f"Federated Catalog participant context '{exc}' does not exist")


@router.post(
    "/credentials",
    summary="Issue the Federated Catalog's missing credentials into its Identity Hub (admin)",
)
async def issue_fc_credentials(force: bool = False, token: str = Depends(require_admin_token)):
    """Runs the same issuance as startup: credential types the catalog is missing are
    issued and pushed, the ones it already holds are left alone. Use `force=true` to
    re-issue everything, e.g. to renew before expiry."""
    try:
        return await fc_credential_service.ensure_credentials(force=force)
    except ParticipantContextMissing as exc:
        raise HTTPException(status_code=404, detail=f"Federated Catalog participant context '{exc}' does not exist")
