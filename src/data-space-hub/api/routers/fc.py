from typing import Annotated, Any, Dict, List, Optional

from api.core.logging_config import setup_logging
from api.models.db import Connector
from api.models.dto.requests import FcTargetDeleteRequest
from api.models.dto.responses import FcTargetConnectorRef, FcTargetDeleteResponse, FcTargetResponse
from api.services.app.fc_credential_service import ParticipantContextMissing, fc_credential_service
from api.services.clients import async_postgres_service, federated_catalog_service
from api.services.helper import require_admin_or_api_key
from fastapi import APIRouter, Body, Depends, HTTPException, status

logger = setup_logging()
router = APIRouter(prefix="/fc", tags=["Federated Catalog"])


def _fold_encoded_colons(did: str) -> str:
    """Match key for a DID: the catalog may store the did:web host colon as %3A while the
    hub stores it literally (or the other way round)."""
    return did.replace("%3A", ":").replace("%3a", ":")


async def _find_connector(did: str) -> Optional[Connector]:
    """The stored connector for a catalog entry, preferring the visible one when a DID is
    reused by several connectors."""
    for lookup in (
        async_postgres_service.get_visible_connector_by_did,
        async_postgres_service.get_connector_by_did,
    ):
        for candidate in (did, _fold_encoded_colons(did)):
            connector = await lookup(candidate)
            if connector:
                return connector
    return None


async def _connectors_by_did(node_ids: List[str]) -> Dict[str, FcTargetConnectorRef]:
    """Hub connectors carrying any of the given catalog node ids, keyed by folded DID."""
    candidates = {v for node_id in node_ids for v in (node_id, _fold_encoded_colons(node_id))}
    rows = await async_postgres_service.list_connectors_by_dids(sorted(candidates))
    return {
        _fold_encoded_colons(connector.did): FcTargetConnectorRef(
            id=str(connector.id),
            name=connector.name,
            participant_id=str(connector.participant_id),
            participant_name=participant_name,
            is_virtual=bool(connector.is_virtual),
            visible_in_catalog=bool(connector.visible_in_catalog),
        )
        for connector, participant_name in rows
    }


@router.get(
    "/targets",
    response_model=List[FcTargetResponse],
    summary="List all target nodes registered in the Federated Catalog (admin)",
)
async def list_fc_targets(_: None = Depends(require_admin_or_api_key)):
    """
    The Federated Catalog's target nodes, each joined with the hub connector that owns
    its DID so the admin portal can show who an entry belongs to. `connector` is null
    for entries with no stored connector.
    """
    nodes: List[Dict[str, Any]] = await federated_catalog_service.list_target_nodes()
    by_did = await _connectors_by_did([n["id"] for n in nodes if n.get("id")])
    return [
        FcTargetResponse(
            id=node.get("id"),
            url=node.get("url"),
            name=node.get("name"),
            supportedProtocols=node.get("supportedProtocols") or [],
            connector=by_did.get(_fold_encoded_colons(node.get("id", ""))),
        )
        for node in nodes
        if node.get("id")
    ]


@router.post(
    "/targets/delete",
    response_model=FcTargetDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Remove an entry from the Federated Catalog (admin)",
)
async def delete_fc_target(
    body: Annotated[FcTargetDeleteRequest, Body()],
    _: None = Depends(require_admin_or_api_key),
):
    """
    Removes the target node so the crawler stops visiting it, then hides the matching hub
    connector. The connector row, its participant and its credentials are kept - this is a
    catalog-visibility switch, not an offboarding. Entries with no stored connector are
    just dropped from the catalog.
    """
    did = body.participant_id
    # Catalog first: if the DB were flipped first and this failed, the crawler would keep
    # visiting a connector the hub reports as hidden.
    removed = await federated_catalog_service.delete_target_node(did)

    connector = await _find_connector(did)
    visibility_disabled = False
    if connector and connector.visible_in_catalog:
        updated = await async_postgres_service.update_connector(connector.id, {"visible_in_catalog": False})
        if not updated:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Removed '{did}' from the Federated Catalog but failed to hide connector "
                       f"'{connector.name}' in the database. Re-run to retry.",
            )
        visibility_disabled = True

    if not removed and not connector:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No Federated Catalog entry or connector for '{did}'",
        )

    logger.info(
        f"Admin removed FC entry '{did}' (catalog: {removed}, connector hidden: {visibility_disabled})"
    )
    return FcTargetDeleteResponse(
        message="Catalog entry removed" if removed else "Catalog entry was already absent",
        participant_id=did,
        removed_from_catalog=removed,
        connector_id=str(connector.id) if connector else None,
        connector_name=connector.name if connector else None,
        visibility_disabled=visibility_disabled,
    )


@router.get(
    "/credentials",
    summary="List the Federated Catalog's own credentials in its Identity Hub (admin)",
)
async def list_fc_credentials(_: None = Depends(require_admin_or_api_key)):
    """The VCs the catalog presents when crawling connectors."""
    try:
        return await fc_credential_service.list_credentials()
    except ParticipantContextMissing as exc:
        raise HTTPException(status_code=404, detail=f"Federated Catalog participant context '{exc}' does not exist")


@router.post(
    "/credentials",
    summary="Issue the Federated Catalog's missing credentials into its Identity Hub (admin)",
)
async def issue_fc_credentials(force: bool = False, _: None = Depends(require_admin_or_api_key)):
    """Runs the same issuance as startup: credential types the catalog is missing are
    issued and pushed, the ones it already holds are left alone. Use `force=true` to
    re-issue everything, e.g. to renew before expiry."""
    try:
        return await fc_credential_service.ensure_credentials(force=force)
    except ParticipantContextMissing as exc:
        raise HTTPException(status_code=404, detail=f"Federated Catalog participant context '{exc}' does not exist")
