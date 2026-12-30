"""Hands issued credentials to the holders' wallets and answers the wallets' requests (DCP)."""
from collections.abc import Callable
from typing import Optional
from uuid import UUID

from api.core.logging_config import setup_logging
from api.v2 import db
from api.v2.clock import now
from api.v2.credentials.dates import iso
from api.v2.wallets import DeliveryError, Parcel, Wallets
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = setup_logging()

SessionFactory = Callable[[], AsyncSession]


def pending(holder_did: Optional[str] = None):
    statement = select(db.Credential).where(
        db.Credential.delivery == "pending", db.Credential.status == "valid", db.Credential.valid_until > now(), db.Credential.jwt.is_not(None)
    )
    return statement.where(db.Credential.holder_did == holder_did) if holder_did else statement


def _parcel(credential: db.Credential) -> Parcel:
    return Parcel(
        credential_id=str(credential.id),
        type=credential.type,
        jwt=credential.jwt,
        claims=credential.claims,
        issuer_did=credential.issuer_did,
        valid_from=iso(credential.valid_from),
        valid_until=iso(credential.valid_until),
        holder_did=credential.holder_did,
        hosted=credential.holder.hosting_provider_id is not None,
        credential_service=credential.holder.credential_service,
        holder_pid=credential.holder_pid,
    )


async def deliver(session: AsyncSession, credential_id: UUID, wallets: Wallets) -> bool:
    """One attempt. A failure is logged, and the credential stays pending for the next attempt."""
    credential = (await session.scalars(pending().where(db.Credential.id == credential_id).execution_options(populate_existing=True))).first()
    if not credential:
        return False
    parcel = _parcel(credential)
    credential.delivery_attempted_at = now()
    # The wallet may answer an offer before the call returns, so no transaction stays open over it.
    await session.commit()
    try:
        delivered = await wallets.deliver(parcel)
    except DeliveryError as e:
        logger.warning(f"Credential {parcel.credential_id} not delivered to {parcel.holder_did}: {e}")
        return False
    if delivered:
        credential.delivery = "delivered"
        await session.commit()
    return delivered


async def forget_request(session: AsyncSession, credential_id: UUID) -> None:
    """The wallet no longer accepts its own request, so the credential is offered again."""
    credential = await session.get(db.Credential, credential_id, populate_existing=True)
    if credential and credential.delivery == "pending":
        credential.holder_pid = None
        await session.commit()


async def record_request(session: AsyncSession, holder_did: str, holder_pid: str, requested: list[str]) -> list[UUID]:
    """The pending credentials that a wallet's request covers: those it names, or all of its holder's,
    as Identity Hub 0.17 does not return the identifiers of the offer."""
    waiting = (await session.scalars(pending(holder_did).order_by(db.Credential.issued_at))).unique().all()
    named = [c for c in waiting if str(c.id) in requested]
    covered = named or waiting
    for credential in covered:
        credential.holder_pid = holder_pid
    await session.commit()
    return [c.id for c in covered]
