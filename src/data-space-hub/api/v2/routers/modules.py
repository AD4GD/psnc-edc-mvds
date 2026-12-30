"""The optional modules of the framework: delegation (P23) and access authorization (P28)."""
from typing import Literal, Optional

from api.core.database import get_db
from api.v2.did import DidResolver, get_did_resolver
from api.v2.paging import Paging, paging
from api.v2.schemas import (
    AccessAuthorization,
    AccessAuthorizationStatus,
    AccessDecision,
    AccessRequest,
    Delegation,
    NewAccessGrant,
    NewAccessRequest,
    NewDelegation,
    OptionalReason,
    Page,
    RequestDecision,
    RequestStatus,
    Session,
)
from api.v2.services import access, delegations
from api.v2.services.providers import Mailer, get_mailer
from api.v2.session import current_session, require_role
from api.v2.wallets import Wallets, get_wallets
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

delegation_router = APIRouter(tags=["Delegation"])
access_router = APIRouter(tags=["Access authorization"])


@delegation_router.get("/delegations", response_model=Page[Delegation], summary="The delegations the caller may see")
async def list_delegations(
    page: Paging = Depends(paging),
    participant_id: Optional[str] = Query(None, alias="participantId"),
    side: Optional[Literal["delegator", "delegate"]] = None,
    status: Optional[Literal["requested", "active", "rejected", "revoked", "expired"]] = None,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[Delegation]:
    return await delegations.list_delegations(db, caller, page, participant_id, side, status)


@delegation_router.post("/delegations", response_model=Delegation, summary="Request a delegation, signed by the delegator")
async def request_delegation(
    body: NewDelegation,
    caller: Session = Depends(require_role("participant")),
    db: AsyncSession = Depends(get_db),
    resolver: DidResolver = Depends(get_did_resolver),
) -> Delegation:
    return await delegations.request(db, caller, body, resolver)


@delegation_router.post("/delegations/{delegation_id}/revocation", response_model=Delegation, summary="Revoke a delegation")
async def revoke_delegation(
    delegation_id: str, caller: Session = Depends(require_role("participant")), db: AsyncSession = Depends(get_db)
) -> Delegation:
    return await delegations.revoke(db, caller, delegation_id)


@delegation_router.post("/delegations/{delegation_id}/decision", response_model=Delegation, summary="Issue the DelegationCredential or refuse it")
async def decide_delegation(
    delegation_id: str,
    body: RequestDecision,
    caller: Session = Depends(require_role("issuer")),
    db: AsyncSession = Depends(get_db),
    wallets: Wallets = Depends(get_wallets),
) -> Delegation:
    return await delegations.decide(db, caller, delegation_id, body, wallets)


class AccessQuery:
    def __init__(
        self,
        participant_id: Optional[str] = Query(None, alias="participantId"),
        side: Optional[Literal["provider", "consumer", "passer"]] = None,
        provider_id: Optional[str] = Query(None, alias="providerId"),
        community_id: Optional[str] = Query(None, alias="communityId"),
        q: Optional[str] = None,
    ):
        self.filters = {"participant_id": participant_id, "side": side, "provider_id": provider_id, "community_id": community_id, "q": q}


@access_router.get("/access-requests", response_model=Page[AccessRequest], summary="Access requests, the undecided ones first")
async def list_access_requests(
    page: Paging = Depends(paging),
    query: AccessQuery = Depends(),
    status: Optional[RequestStatus] = None,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[AccessRequest]:
    return await access.list_requests(db, caller, page, status, **query.filters)


@access_router.post("/access-requests", response_model=AccessRequest, summary="Ask a provider for access to its offerings")
async def request_access(
    body: NewAccessRequest,
    caller: Session = Depends(require_role("participant")),
    db: AsyncSession = Depends(get_db),
    mailer: Mailer = Depends(get_mailer),
) -> AccessRequest:
    return await access.request(db, caller, body, mailer)


@access_router.post("/access-requests/{request_id}/decision", response_model=AccessRequest, summary="Decide on an access request")
async def decide_access_request(
    request_id: str,
    body: AccessDecision,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
    wallets: Wallets = Depends(get_wallets),
    mailer: Mailer = Depends(get_mailer),
) -> AccessRequest:
    return await access.decide(db, caller, request_id, body, wallets, mailer)


@access_router.get("/access-authorizations", response_model=Page[AccessAuthorization], summary="Access authorizations, those in effect first")
async def list_access_authorizations(
    page: Paging = Depends(paging),
    query: AccessQuery = Depends(),
    status: Optional[list[AccessAuthorizationStatus]] = Query(None),
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[AccessAuthorization]:
    return await access.list_authorizations(db, caller, page, status, **query.filters)


@access_router.post(
    "/access-authorizations/{authorization_id}/effect",
    response_model=AccessAuthorization,
    summary="Report that the policy or registry entry is in place",
)
async def confirm_access_authorization(
    authorization_id: str,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
    mailer: Mailer = Depends(get_mailer),
) -> AccessAuthorization:
    return await access.confirm(db, caller, authorization_id, mailer)


@access_router.post("/access-authorizations/{authorization_id}/withdrawal", response_model=AccessAuthorization, summary="Withdraw an authorization")
async def withdraw_access_authorization(
    authorization_id: str, body: OptionalReason, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> AccessAuthorization:
    return await access.withdraw(db, caller, authorization_id, body.reason)


@access_router.post("/access-authorizations/{authorization_id}/grants", response_model=AccessAuthorization, summary="Pass an authorization on")
async def pass_on_access_authorization(
    authorization_id: str,
    body: NewAccessGrant,
    caller: Session = Depends(require_role("participant")),
    db: AsyncSession = Depends(get_db),
    wallets: Wallets = Depends(get_wallets),
    mailer: Mailer = Depends(get_mailer),
) -> AccessAuthorization:
    return await access.pass_on(db, caller, authorization_id, body, wallets, mailer)
