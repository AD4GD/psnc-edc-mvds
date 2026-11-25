from typing import List, Optional
from uuid import UUID

from api.services.app.status_list_service import STATUS_PURPOSE, status_list_service
from api.services.helper import require_admin_or_api_key
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

router = APIRouter(tags=["Credential status"])


class RevokeRequest(BaseModel):
    credential_ids: List[UUID] = Field(default_factory=list, description="Ids of the VCs to revoke (the `id` inside the VC)")
    holder_did: Optional[str] = Field(None, description="Revoke every credential issued to this DID")


@router.get(
    f"/status-lists/{STATUS_PURPOSE}",
    summary="Revocation status list (public, BitstringStatusListCredential as JWT)",
    response_class=Response,
)
async def revocation_status_list():
    """Public by design: verifiers (connectors, Identity Hubs) fetch it without credentials."""
    return Response(content=await status_list_service.status_list_jwt(), media_type="application/vc+jwt")


@router.post(
    "/verifiable-credentials/revoke",
    summary="Revoke issued VCs (admin token or x-api-key)",
    dependencies=[Depends(require_admin_or_api_key)],
)
async def revoke(body: RevokeRequest):
    if not body.credential_ids and not body.holder_did:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Give credential_ids or holder_did")
    revoked = await status_list_service.revoke(body.credential_ids, body.holder_did)
    return {"revoked": [str(i) for i in revoked]}


@router.get(
    "/verifiable-credentials/status",
    summary="Status-list entries of issued VCs (admin)",
    dependencies=[Depends(require_admin_or_api_key)],
)
async def list_status(holder_did: Optional[str] = None):
    return [{
        "status_index": e.status_index,
        "credential_id": str(e.credential_id),
        "credential_type": e.credential_type,
        "holder_did": e.holder_did,
        "created_at": e.created_at.isoformat() if e.created_at else None,
        "revoked_at": e.revoked_at.isoformat() if e.revoked_at else None,
    } for e in await status_list_service.list_entries(holder_did)]
