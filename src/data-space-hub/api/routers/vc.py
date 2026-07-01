from __future__ import annotations

from typing import Annotated, Optional

from api.core.logging_config import setup_logging
from api.models.dto.responses import SimpleMessageResponse, VCResponse, RequestVcResponse
from api.services.app import vc_saver_service
from api.services.helper import require_dsh_api_key, get_bearer_token
from fastapi import APIRouter, Body, Depends, Header, status
from fastapi.responses import JSONResponse
from api.models.dto.requests import InsertVcRequest
from api.services.clients import federated_catalog_service, keycloak_service, async_postgres_service

logger = setup_logging()
router = APIRouter(prefix="/verifiable-credentials", tags=["Verifiable Credentials"])


@router.get(
    "",
    response_model=SimpleMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Test endpoint",
)
def test_endpoint():
    return SimpleMessageResponse(message="Test endpoint reached successfully")


@router.post(
    "/issue",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Issue VCs for a participant (API key protected)",
    dependencies=[Depends(require_dsh_api_key)],
)
async def issue_vc(body: Annotated[InsertVcRequest, Body()]):
    """Issue VCs and register in Federated Catalog. Requires x-api-key."""
    await vc_saver_service.issue_and_store_vcs(body)
    await federated_catalog_service.create_target_node(body.connector_did, body.connector_dsp_url)
    return None


@router.post(
    "/request",
    status_code=status.HTTP_200_OK,
    response_model=RequestVcResponse,
    summary="Request VC issuance (open to native participants and external users)",
)
async def request_vc(body: Annotated[InsertVcRequest, Body()], authorization: Optional[str] = Header(None)):
    """Request VC issuance. Issues VCs, registers in FC, and returns the generated credentials so the requester can install them."""
    # Resolve the participant only if a valid token is supplied. Any failure falls
    # back to an anonymous request rather than rejecting it.
    participant = None
    if authorization:
        parts = authorization.split()
        token = parts[1] if len(parts) == 2 and parts[0].lower() == "bearer" else None
        if token:
            try:
                keycloak_service.introspect_token(token)
                keycloak_id = keycloak_service.get_keycloak_id_from_token(token)
                if keycloak_id:
                    participant = await async_postgres_service.get_participant_by_keycloak_id(keycloak_id)
            except Exception:
                participant = None

    try:
        generated = await vc_saver_service.issue_and_store_vcs(
            body, participant_id=str(participant.id) if participant else None
        )
        await federated_catalog_service.create_target_node(body.connector_did, body.connector_dsp_url)

        if participant:
            await async_postgres_service.update_participant(
                participant.id,
                {
                    "data_space_components": {
                        "connector_did": body.connector_did,
                        "connector_dsp_url": body.connector_dsp_url,
                        "identity_hub_identity_url": body.identity_hub_identity_url,
                        "identity_hub_api_key": body.identity_hub_api_key,
                    }
                },
            )

        return RequestVcResponse(
            message="VCs issued and connector registered successfully",
            credentials=generated,
        )
    except Exception as e:
        logger.error(f"VC request failed (participant={participant.id if participant else None}): {e}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"error": f"VC issuance failed: {str(e)}"},
        )


@router.get(
    "/mine",
    status_code=status.HTTP_200_OK,
    summary="List issued VCs for the authenticated participant",
)
async def get_my_vcs(token: str = Depends(get_bearer_token)):
    """Returns all issued VCs recorded for the authenticated participant."""
    try:
        keycloak_service.introspect_token(token)
    except Exception:
        return JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"error": "Invalid or expired token"})

    keycloak_id = keycloak_service.get_keycloak_id_from_token(token)
    if not keycloak_id:
        return JSONResponse(status_code=status.HTTP_403_FORBIDDEN, content={"error": "No participant linked"})

    participant = await async_postgres_service.get_participant_by_keycloak_id(keycloak_id)
    if not participant:
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"error": "Participant not found"})

    credentials = await async_postgres_service.list_issued_credentials(participant_id=str(participant.id))
    return [c.to_dict() for c in credentials]
