from typing import Annotated, List, Optional
from uuid import UUID, uuid4

from api.core.logging_config import setup_logging
from api.core.settings import OnboardingSettings
from api.models.dto.requests import (
    ConnectorCreateRequest,
    ConnectorUpdateRequest,
    IShareIdentityRequest,
    ParticipantUpdateRequest,
    VirtualConnectorRegistrationRequest,
)
from api.models.dto.responses import (
    IShareIdentityResponse,
    ParticipantResponse,
    SimpleMessageResponse,
    VirtualConnectorInfoResponse,
    VirtualConnectorRegistrationResponse,
)
from api.services.app import participant_service, virtual_registration_service
from api.services.clients import async_postgres_service, federated_catalog_service
from api.services.helper import (
    get_bearer_token,
    get_onboarding_participant,
    require_admin_or_self,
    require_admin_token,
    require_ishare_onboarding,
)
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status

logger = setup_logging()
router = APIRouter(prefix="/participants", tags=["Participant"])

@router.get(
    "/list",
    response_model=List[ParticipantResponse],
    status_code=status.HTTP_200_OK,
    summary="Get list of all participants (admin)",
    responses={status.HTTP_204_NO_CONTENT: {"message": "No participant found"}},
)
async def get_all_participants(offset: int = 0, limit: int | None = None, token: str = Depends(require_admin_token)):
    """
    List all participants.
    Requires an admin Keycloak token.
    """
    return await participant_service.get_all_participants(token, offset, limit)


@router.get("/count", response_model=int, status_code=status.HTTP_200_OK, summary="Get participants count")
async def get_participants_count(token: str = Depends(require_admin_token)):
    return await participant_service.get_participants_count(token)


# ── Self-service: connectors (each carries its own DID + participant context) ──
# NOTE: all /me routes must be declared before the /{participant_id} routes.

async def _ensure_did_free_in_fc(did: str, exclude_connector_id=None) -> None:
    """The FC keys target nodes by DID (node id = counterPartyId), so two visible
    connectors with the same DID would silently overwrite each other."""
    existing = await async_postgres_service.get_visible_connector_by_did(did, exclude_connector_id)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Another connector ('{existing.name}') with DID {did} is already visible in the "
                   "federated catalog. Hide it first or use a distinct DID.",
        )


@router.get(
    "/me",
    status_code=status.HTTP_200_OK,
    summary="Get own participant (with connectors)",
)
async def get_me_participant(participant=Depends(get_onboarding_participant)):
    return participant.to_dict()


@router.get(
    "/me/connectors",
    status_code=status.HTTP_200_OK,
    summary="List own connectors",
)
async def list_my_connectors(participant=Depends(get_onboarding_participant)):
    connectors = await async_postgres_service.list_connectors(participant.id)
    return [c.to_dict() for c in connectors]


@router.post(
    "/me/connectors",
    status_code=status.HTTP_201_CREATED,
    summary="Register a connector",
)
async def create_my_connector(
    body: Annotated[ConnectorCreateRequest, Body()],
    participant=Depends(get_onboarding_participant),
):
    if body.visible_in_catalog:
        await _ensure_did_free_in_fc(body.did)

    connector = await async_postgres_service.create_connector({
        "id": uuid4(),
        "participant_id": participant.id,
        "name": body.name,
        "did": body.did,
        "participant_context_id": body.participant_context_id,
        "dsp_url": str(body.dsp_url) if body.dsp_url else None,
        "identity_hub_url": body.identity_hub_url,
        "visible_in_catalog": body.visible_in_catalog,
    })
    if not connector:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create connector")

    if connector.visible_in_catalog:
        try:
            await federated_catalog_service.create_target_node(
                connector.did, connector.dsp_url, connector.participant_context_id)
        except HTTPException:
            # keep DB and FC consistent: roll the connector back to invisible
            await async_postgres_service.update_connector(connector.id, {"visible_in_catalog": False})
            raise

    return connector.to_dict()


@router.get(
    "/me/virtual-connector-registration",
    status_code=status.HTTP_200_OK,
    response_model=VirtualConnectorInfoResponse,
    summary="Get the participant's virtual connector registration",
)
async def get_virtual_connector_registration(participant=Depends(get_onboarding_participant)):
    """Returns the current virtual-connector registration (login, DID, connector
    password, catalog visibility) or `{registered: false}`."""
    return await virtual_registration_service.get_registration(participant)


@router.post(
    "/me/virtual-connector-registration",
    status_code=status.HTTP_201_CREATED,
    response_model=VirtualConnectorRegistrationResponse,
    summary="Self-register in the dataspace's virtual connector",
)
async def register_virtual_connector(
    body: Annotated[VirtualConnectorRegistrationRequest, Body()],
    participant=Depends(get_onboarding_participant),
):
    """Provisions a participant context in the shared virtual connector and its
    Identity Hub, issues VCs, and creates a dedicated Keycloak user. The chosen
    `login` becomes the participant context id and the last segment of the DID.
    Fails if the participant is already registered (offboard first)."""
    if body.ishare and not OnboardingSettings.ishare:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="iSHARE identities are not supported here")
    return await virtual_registration_service.register(
        participant, body.login, body.visible_in_catalog, body.ishare
    )


@router.put(
    "/me/virtual-connector-registration/ishare-identity",
    dependencies=[Depends(require_ishare_onboarding)],
    status_code=status.HTTP_200_OK,
    response_model=IShareIdentityResponse,
    summary="Set or replace the managed connector's iSHARE identity",
)
async def set_ishare_identity(
    body: Annotated[IShareIdentityRequest, Body()],
    participant=Depends(get_onboarding_participant),
):
    """Stores the participant's iSHARE party id and its CA-issued key and certificate.
    The material is written into the virtual connector's vault and referenced from the
    participant context config; the key is never stored by the hub or returned. Use the
    same call to rotate an expiring certificate."""
    return await virtual_registration_service.set_ishare_identity(participant, body)


@router.delete(
    "/me/virtual-connector-registration/ishare-identity",
    dependencies=[Depends(require_ishare_onboarding)],
    status_code=status.HTTP_200_OK,
    response_model=SimpleMessageResponse,
    summary="Remove the managed connector's iSHARE identity",
)
async def remove_ishare_identity(participant=Depends(get_onboarding_participant)):
    """Deletes the key and certificate from the vault and drops the party id from the
    participant context config; the context falls back to the host party."""
    return await virtual_registration_service.remove_ishare_identity(participant)


@router.delete(
    "/me/virtual-connector-registration",
    status_code=status.HTTP_200_OK,
    response_model=SimpleMessageResponse,
    summary="Offboard from the dataspace's virtual connector",
)
async def offboard_virtual_connector(participant=Depends(get_onboarding_participant)):
    """Removes everything the registration created (connector + Identity Hub
    participant contexts, Keycloak user, catalog entry, issued credentials),
    freeing the login for reuse."""
    return await virtual_registration_service.offboard(participant)


@router.put(
    "/me/connectors/{connector_id}",
    status_code=status.HTTP_200_OK,
    summary="Update a connector (incl. federated catalog visibility)",
)
async def update_my_connector(
    connector_id: UUID,
    body: Annotated[ConnectorUpdateRequest, Body()],
    participant=Depends(get_onboarding_participant),
):
    connector = await async_postgres_service.get_connector(connector_id)
    if not connector or connector.participant_id != participant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")
    if connector.is_virtual:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This is a managed virtual connector and cannot be edited. Offboard to remove it.",
        )

    fields = body.model_dump(exclude_none=True)
    if "dsp_url" in fields:
        fields["dsp_url"] = str(fields["dsp_url"])

    was_visible = connector.visible_in_catalog
    old_did = connector.did
    fc_fields_changed = any(f in fields for f in ("did", "participant_context_id", "dsp_url"))

    will_be_visible = fields.get("visible_in_catalog", was_visible)
    if will_be_visible:
        if not fields.get("dsp_url", connector.dsp_url):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="dsp_url is required when the connector is visible in the Federated Catalog",
            )
        await _ensure_did_free_in_fc(fields.get("did", old_did), exclude_connector_id=connector_id)

    updated = await async_postgres_service.update_connector(connector_id, fields)
    if not updated:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to update connector")

    try:
        if was_visible and not updated.visible_in_catalog:
            await federated_catalog_service.delete_target_node(old_did)
        elif updated.visible_in_catalog and (not was_visible or fc_fields_changed):
            if was_visible:
                await federated_catalog_service.delete_target_node(old_did)
            await federated_catalog_service.create_target_node(
                updated.did, updated.dsp_url, updated.participant_context_id)
    except HTTPException:
        # FC sync failed: revert visibility so the UI reflects reality
        await async_postgres_service.update_connector(connector_id, {"visible_in_catalog": was_visible})
        raise

    return updated.to_dict()


@router.delete(
    "/me/connectors/{connector_id}",
    response_model=SimpleMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a connector",
)
async def delete_my_connector(connector_id: UUID, participant=Depends(get_onboarding_participant)):
    connector = await async_postgres_service.get_connector(connector_id)
    if not connector or connector.participant_id != participant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connector not found")
    if connector.is_virtual:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This is a managed virtual connector and cannot be deleted here. Use offboard instead.",
        )

    if connector.visible_in_catalog:
        await federated_catalog_service.delete_target_node(connector.did)

    if not await async_postgres_service.delete_connector(connector_id):
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to delete connector")
    return SimpleMessageResponse(message="Connector deleted")


@router.delete(
    "/me",
    response_model=SimpleMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Self-offboard: remove your own organization from the Data Space",
)
async def offboard_self(
    reason: Optional[str] = Query(None, description="Optional reason for leaving"),
    participant=Depends(get_onboarding_participant),
    token: str = Depends(get_bearer_token),
):
    """
    Authenticated participant removes their own organization.
    Deletes their Keycloak account, participant record, and sends a confirmation email.
    """
    return await participant_service.offboard_self(token, participant, reason=reason or "")


@router.get(
    "/{participant_id}",
    response_model=ParticipantResponse,
    status_code=status.HTTP_200_OK,
    summary="Get participant by id (admin or self)",
    responses={status.HTTP_204_NO_CONTENT: {"message": "No participant found"}},
)
async def get_participant(participant_id: UUID, token: str = Depends(require_admin_or_self)):
    """
    Return participant. Admins allowed; non-admins only for their own participant.
    """
    return await participant_service.get_participant(token, participant_id=participant_id)


@router.put(
    "/{participant_id}",
    response_model=SimpleMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Update participant by id (admin or self)",
)
async def update_participant(
    participant_id: UUID,
    participant: Annotated[ParticipantUpdateRequest, Body()],
    token: str = Depends(require_admin_or_self),
):
    """
    Admins allowed; non-admins only for their own participant.
    """
    return await participant_service.update_participant(token, participant_id, participant)


@router.delete(
    "/{participant_id}",
    response_model=SimpleMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Offboard participant (admin only)",
)
async def delete_participant(
    participant_id: str,
    reason: Optional[str] = Query(None, description="Optional reason for offboarding"),
    token: str = Depends(require_admin_token),
):
    """
    Admin removes a participant from the Data Space.
    Deletes their Keycloak account, participant DB record, and sends an offboarding email.
    """
    return await participant_service.delete_participant(token, participant_id, reason=reason or "")
