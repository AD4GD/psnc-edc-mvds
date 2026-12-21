from __future__ import annotations

from typing import Annotated
from uuid import UUID

from api.core.logging_config import setup_logging
from api.models.dto.responses import SimpleMessageResponse
from api.services.app import vc_saver_service
from api.services.helper import get_onboarding_participant, get_current_participant, require_dsh_api_key, require_ishare_onboarding
from fastapi import APIRouter, Body, Depends, HTTPException, status
from api.core.settings import OnboardingSettings
from api.models.dto.requests import (
    DeleteCredentialRequest,
    IdentityHubAccessRequest,
    InsertVcRequest,
    IssueVcRequest,
    ListIhCredentialsRequest,
    OrderCredentialsRequest,
    OrderStatusRequest,
    PushVcRequest,
)
from api.services.app.vc_generator_service import (
    DATAPROCESSOR_CREDENTIAL,
    MEMBERSHIP_CREDENTIAL,
    build_dataprocessor_claims,
    build_membership_claims,
)
from api.services.app.connector_credentials_service import connector_credentials_service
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
    """Bootstrap all-in-one flow used by init-identity-hub: issue VCs, push them to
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
async def request_vc(body: Annotated[IssueVcRequest, Body()], participant=Depends(get_onboarding_participant)):
    """Issues the requested VC types for the given registered connector and
    records them. MembershipCredential claims come from the participant's
    profile; DataProcessorCredential claims are declared by the user in the
    request. Pushing to an Identity Hub and Federated Catalog registration are
    separate, explicit actions."""
    connector = await async_postgres_service.get_connector(UUID(body.connector_id))
    if not connector or connector.participant_id != participant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    credential_types = list(dict.fromkeys(body.credential_types))
    if OnboardingSettings.ishare and MEMBERSHIP_CREDENTIAL in credential_types:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="MembershipCredential is not issued on iSHARE: the membership comes from the iSHARE issuer")
    if not credential_types:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="At least one credential type is required")

    claims_by_type = {}
    if MEMBERSHIP_CREDENTIAL in credential_types:
        claims_by_type[MEMBERSHIP_CREDENTIAL] = build_membership_claims(participant)
    if DATAPROCESSOR_CREDENTIAL in credential_types:
        if not body.claims:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Claims are required for DataProcessorCredential")
        claims_by_type[DATAPROCESSOR_CREDENTIAL] = build_dataprocessor_claims(body.claims.region, body.claims.purpose)

    records = await vc_saver_service.generate_and_store(
        connector, credential_types, claims_by_type, participant_id=str(participant.id)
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


@router.post(
    "/identity-hub/credentials",
    status_code=status.HTTP_200_OK,
    summary="List credentials stored in a connector's Identity Hub",
)
async def list_identity_hub_credentials(body: Annotated[ListIhCredentialsRequest, Body()], participant=Depends(get_current_participant)):
    """Proxies a credential listing to the connector's Identity Hub. Pure
    passthrough: the API key is used to forward this single request and is
    never stored or logged."""
    connector = await async_postgres_service.get_connector(UUID(body.connector_id))
    if not connector or connector.participant_id != participant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")

    return await vc_saver_service.list_identity_hub_credentials(
        connector.participant_context_id, body.identity_hub_identity_url, body.identity_hub_api_key
    )


async def _own_connector(connector_id: UUID, participant):
    connector = await async_postgres_service.get_connector(connector_id)
    if not connector or connector.participant_id != participant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")
    return connector


@router.post(
    "/connectors/{connector_id}/credentials/state",
    status_code=status.HTTP_200_OK,
    summary="Credentials in a connector's Identity Hub, newest per type, with revocation checked (iSHARE profile)",
    dependencies=[Depends(require_ishare_onboarding)],
)
async def connector_credentials_state(connector_id: UUID, body: Annotated[IdentityHubAccessRequest, Body()], participant=Depends(get_onboarding_participant)):
    """The Identity Hub shows a revoked credential as ISSUED, so the hub reads the credential's status list bit itself.
    The API key is used for this request only and never stored or logged."""
    return await connector_credentials_service.state(await _own_connector(connector_id, participant), body)


@router.post(
    "/connectors/{connector_id}/credentials/delete",
    status_code=status.HTTP_200_OK,
    summary="Delete one credential from a connector's Identity Hub (iSHARE profile)",
    dependencies=[Depends(require_ishare_onboarding)],
)
async def delete_connector_credential(connector_id: UUID, body: Annotated[DeleteCredentialRequest, Body()], participant=Depends(get_onboarding_participant)):
    """Only credentials of the connector's own Identity Hub context and of a managed type can be deleted. Does not revoke."""
    return await connector_credentials_service.delete(await _own_connector(connector_id, participant), body)


@router.post(
    "/connectors/{connector_id}/credentials/order",
    status_code=status.HTTP_200_OK,
    summary="Order credentials for a connector (iSHARE profile)",
    dependencies=[Depends(require_ishare_onboarding)],
)
async def order_connector_credentials(connector_id: UUID, body: Annotated[OrderCredentialsRequest, Body()], participant=Depends(get_onboarding_participant)):
    """iSHARE types: one request per type through the connector's Identity Hub, answered later (see order-status).
    DataProcessorCredential: issued by the hub and written to the Identity Hub at once."""
    return {"orders": await connector_credentials_service.order(await _own_connector(connector_id, participant), participant, body)}


@router.post(
    "/connectors/{connector_id}/credentials/order-status",
    status_code=status.HTTP_200_OK,
    summary="Outcome of ordered iSHARE credentials (iSHARE profile)",
    dependencies=[Depends(require_ishare_onboarding)],
)
async def connector_credentials_order_status(connector_id: UUID, body: Annotated[OrderStatusRequest, Body()], participant=Depends(get_onboarding_participant)):
    return {"orders": await connector_credentials_service.order_status(await _own_connector(connector_id, participant), body)}


@router.get(
    "/mine",
    status_code=status.HTTP_200_OK,
    summary="List issued VCs for the authenticated participant",
)
async def get_my_vcs(participant=Depends(get_onboarding_participant)):
    """Returns all issued VCs recorded for the authenticated participant."""
    credentials = await async_postgres_service.list_issued_credentials(participant_id=str(participant.id))
    return [c.to_dict() for c in credentials]
