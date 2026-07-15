from __future__ import annotations

from typing import Annotated
from uuid import UUID

from api.core.logging_config import setup_logging
from api.models.dto.responses import SimpleMessageResponse
from api.services.app import vc_saver_service
from api.services.helper import get_current_participant, require_dsh_api_key
from fastapi import APIRouter, Body, Depends, HTTPException, status
from api.models.dto.requests import InsertVcRequest, IssueVcRequest, PushVcRequest
from api.services.clients import federated_catalog_service, async_postgres_service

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
    summary="Issue VCs for a participant (API key protected, bootstrap)",
    dependencies=[Depends(require_dsh_api_key)],
)
async def issue_vc(body: Annotated[InsertVcRequest, Body()]):
    """Bootstrap all-in-one flow used by init-dataspace: issue VCs, push them to
    the Identity Hub (if an API key is given) and register the connector in the
    Federated Catalog. Requires x-api-key."""
    await vc_saver_service.issue_and_store_vcs(body)
    await federated_catalog_service.create_target_node(body.connector_did, body.connector_dsp_url, body.participant_context_id)
    return None


@router.post(
    "/request",
    status_code=status.HTTP_200_OK,
    summary="Issue VCs for one of the participant's connectors",
)
async def request_vc(body: Annotated[IssueVcRequest, Body()], participant=Depends(get_current_participant)):
    """Issues VCs for the given registered connector (its DID + participant
    context ID) and records them. Pushing to an Identity Hub and Federated
    Catalog registration are separate, explicit actions."""
    connector = await async_postgres_service.get_connector(UUID(body.connector_id))
    if not connector or connector.participant_id != participant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    records = await vc_saver_service.generate_and_store(
        connector, participant_id=str(participant.id)
    )
    return {"message": "VCs issued successfully", "credentials": records}


@router.post(
    "/{vc_id}/push",
    status_code=status.HTTP_200_OK,
    response_model=SimpleMessageResponse,
    summary="Push an issued VC to the participant's Identity Hub",
)
async def push_vc(vc_id: UUID, body: Annotated[PushVcRequest, Body()], participant=Depends(get_current_participant)):
    """Pushes a previously issued VC to the given Identity Hub. The API key is
    used for this request only and never stored."""
    credential = await async_postgres_service.get_issued_credential(vc_id)
    if not credential or str(credential.participant_id) != str(participant.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found")

    metadata = credential.credential_metadata or {}
    raw_vc = metadata.get("raw_vc")
    participant_context_id = metadata.get("participant_context_id")
    if not raw_vc or not participant_context_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Credential has no stored VC payload and cannot be pushed",
        )

    await vc_saver_service.push_to_identity_hub(
        raw_vc, participant_context_id, body.identity_hub_identity_url, body.identity_hub_api_key
    )
    await async_postgres_service.update_issued_credential(
        credential.id, {"credential_storage_ref": body.identity_hub_identity_url}
    )
    return SimpleMessageResponse(message="VC pushed to Identity Hub successfully")


@router.get(
    "/mine",
    status_code=status.HTTP_200_OK,
    summary="List issued VCs for the authenticated participant",
)
async def get_my_vcs(participant=Depends(get_current_participant)):
    """Returns all issued VCs recorded for the authenticated participant."""
    credentials = await async_postgres_service.list_issued_credentials(participant_id=str(participant.id))
    return [c.to_dict() for c in credentials]
