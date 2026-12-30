"""The issuer service of the Decentralized Claims Protocol 1.0, called by the holders' wallets.

The hub's DID document names it as the service IssuerService. A wallet calls it after the hub has
offered it a credential (api.v2.wallets) and proves its DID with a self-issued token.
"""
import asyncio
from typing import Annotated, Optional
from uuid import UUID

from api.core.database import AsyncSessionLocal, get_db
from api.core.settings import ProjectSettings
from api.v2 import db as tables
from api.v2.clock import now
from api.v2.did import DidError, DidResolver, InvalidJws, Jws, get_did_resolver, verify_signed_by
from api.v2.errors import invalid, not_found, unauthenticated
from api.v2.identities import public_url
from api.v2.ids import parse_id
from api.v2.services import delivery, issuing
from api.v2.services.delivery import SessionFactory
from api.v2.wallets import DCP_CONTEXT, Wallets, credential_object, get_wallets, read_request
from fastapi import APIRouter, BackgroundTasks, Depends, Header
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/dcp", tags=["Wallets"])

# The wallet accepts the credential only once it has processed the answer to its request.
DELIVERY_DELAYS = (1, 4, 15)
CLOCK_SKEW_SECONDS = 60


def get_session_factory() -> SessionFactory:
    return AsyncSessionLocal


async def wallet_did(
    authorization: Annotated[Optional[str], Header()] = None, db: AsyncSession = Depends(get_db), resolver: DidResolver = Depends(get_did_resolver)
) -> str:
    """The holder that signed the request's token."""
    refused = unauthenticated("A self-issued token of a credential's holder is required.")
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer":
        raise refused
    try:
        jws = Jws.parse(token)
    except InvalidJws:
        raise refused
    did, audience, expiry = jws.payload.get("iss"), jws.payload.get("aud"), jws.payload.get("exp")
    if not isinstance(did, str) or jws.payload.get("sub") != did or not isinstance(expiry, (int, float)):
        raise refused
    if expiry + CLOCK_SKEW_SECONDS <= now().timestamp() or ProjectSettings.issuer_did not in (audience if isinstance(audience, list) else [audience]):
        raise refused
    # Only a holder's DID is resolved, so that a stranger cannot make the hub call an address.
    if not await db.scalar(select(tables.Credential.id).where(tables.Credential.holder_did == did).limit(1)):
        raise refused
    try:
        verify_signed_by(jws, did, await resolver.resolve(did))
    except (InvalidJws, DidError):
        raise refused
    return did


async def deliver_requested(sessions: SessionFactory, credential_ids: list[UUID], wallets: Wallets) -> None:
    waiting = list(credential_ids)
    for delay in DELIVERY_DELAYS:
        await asyncio.sleep(delay)
        async with sessions() as session:
            waiting = [c for c in waiting if not await delivery.deliver(session, c, wallets)]
        if not waiting:
            return
    async with sessions() as session:
        for credential_id in waiting:
            await delivery.forget_request(session, credential_id)


@router.post("/credentials", status_code=201, response_class=PlainTextResponse, summary="A wallet requests its credentials (CredentialRequestMessage)")
async def request_credentials(
    message: dict,
    background: BackgroundTasks,
    did: str = Depends(wallet_did),
    db: AsyncSession = Depends(get_db),
    sessions: SessionFactory = Depends(get_session_factory),
    wallets: Wallets = Depends(get_wallets),
) -> PlainTextResponse:
    holder_pid, requested = read_request(message)
    if not holder_pid or len(holder_pid) > 255:
        raise invalid("holderPid is required.")
    covered = await delivery.record_request(db, did, holder_pid, requested)
    if not covered:
        raise not_found("No credential waits for this wallet.")
    background.add_task(deliver_requested, sessions, covered, wallets)
    issuer_pid = str(covered[0])
    # Identity Hub 0.17 takes the body as the issuer's identifier of the request, DCP the Location.
    return PlainTextResponse(issuer_pid, status_code=201, headers={"Location": public_url(f"/dcp/requests/{issuer_pid}")}, background=background)


@router.get("/requests/{request_id}", summary="The state of a wallet's request (CredentialRequestStatus)")
async def get_request_status(request_id: str, did: str = Depends(wallet_did), db: AsyncSession = Depends(get_db)) -> dict:
    pid = parse_id(request_id)
    credential = pid and await db.get(tables.Credential, pid)
    if not credential or credential.holder_did != did or not credential.holder_pid:
        raise not_found("Request not found.")
    return {
        "@context": [DCP_CONTEXT],
        "type": "CredentialStatus",
        "issuerPid": request_id,
        "holderPid": credential.holder_pid,
        "status": "ISSUED" if credential.delivery == "delivered" else "RECEIVED",
    }


@router.get("/metadata", summary="The credentials the hub issues (IssuerMetadata)")
async def get_issuer_metadata() -> dict:
    return {
        "@context": [DCP_CONTEXT],
        "type": "IssuerMetadata",
        "issuer": ProjectSettings.issuer_did,
        "credentialsSupported": [credential_object(credential_type, credential_type) for credential_type in issuing.offered_types()],
    }
