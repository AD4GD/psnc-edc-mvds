"""The issuers' Bitstring Status Lists (core 10.6): positions for new credentials and the signed
lists that verifiers download."""
import asyncio
from typing import Iterable
from uuid import uuid4

from api.v2 import db
from api.v2.clock import now
from api.v2.credentials import status_list, vc_jwt
from api.v2.errors import not_found
from api.v2.identities import Identity, identity_of, public_url
from api.v2.ids import parse_id
from api.v2.schemas import StatusList
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

# Lists are always locked in this order, so that two transactions cannot block each other.
PURPOSES = ("revocation", "suspension")
SET_WHEN = {"revocation": "revoked", "suspension": "suspended"}


async def allocate(session: AsyncSession, issuer: Identity) -> list[db.StatusEntry]:
    """One free position for each purpose. A full list is followed by a new one."""
    entries = []
    for purpose in PURPOSES:
        lists = select(db.StatusList).where(
            db.StatusList.issuer_did == issuer.did, db.StatusList.purpose == purpose, db.StatusList.next_index < db.StatusList.size
        )
        current = (await session.scalars(lists.order_by(db.StatusList.id).limit(1).with_for_update())).first()
        if not current:
            list_id = uuid4()
            current = db.StatusList(
                id=list_id,
                issuer_did=issuer.did,
                purpose=purpose,
                url=public_url(f"/status-lists/{list_id}"),
                size=status_list.MIN_SIZE,
                next_index=0,
                updated_at=now(),
            )
            session.add(current)
            await session.flush()
            await publish(session, current)
        entries.append(db.StatusEntry(purpose=purpose, status_list_id=current.id, status_list=current, position=current.next_index))
        current.next_index += 1
    return entries


async def publish(session: AsyncSession, current: db.StatusList) -> None:
    """Signs the list anew from the stored statuses. The caller holds the lock on its row."""
    issuer = identity_of(current.issuer_did)
    if issuer is None:
        raise ValueError(f"The hub holds no key of {current.issuer_did}.")
    await session.flush()
    positions = await session.scalars(
        select(db.StatusEntry.position)
        .join(db.Credential, db.Credential.id == db.StatusEntry.credential_id)
        .where(db.StatusEntry.status_list_id == current.id, db.Credential.status == SET_WHEN[current.purpose])
    )
    published_at = now()
    credential = status_list.status_list_credential(
        list_url=current.url,
        issuer_did=current.issuer_did,
        purpose=current.purpose,
        encoded_list=status_list.encode(positions, current.size),
        valid_from=published_at,
    )
    signer = issuer.signer
    current.jwt = (await asyncio.to_thread(vc_jwt.sign, credential, signer, published_at)).jwt
    current.legacy_jwt = await asyncio.to_thread(vc_jwt.sign_enveloped, credential, signer, published_at)
    current.updated_at = published_at


async def republish(session: AsyncSession, entries: Iterable[db.StatusEntry]) -> None:
    """Signs every list concerned once, however many of its positions changed."""
    concerned = {(PURPOSES.index(e.purpose), e.status_list_id) for e in entries}
    for _, list_id in sorted(concerned):
        locked = select(db.StatusList).where(db.StatusList.id == list_id).with_for_update().execution_options(populate_existing=True)
        await publish(session, (await session.scalars(locked)).one())


async def published(session: AsyncSession, list_id: str) -> db.StatusList:
    pid = parse_id(list_id)
    found = pid and await session.get(db.StatusList, pid)
    if not found or not found.jwt:
        raise not_found("Status list not found.")
    return found


async def list_all(session: AsyncSession) -> list[StatusList]:
    counts = (
        select(db.StatusEntry.status_list_id, db.Credential.status, func.count().label("n"))
        .join(db.Credential, db.Credential.id == db.StatusEntry.credential_id)
        .group_by(db.StatusEntry.status_list_id, db.Credential.status)
    )
    by_list: dict = {}
    for list_id, status, n in await session.execute(counts):
        by_list.setdefault(list_id, {})[status] = n
    lists = await session.scalars(select(db.StatusList).order_by(db.StatusList.issuer_did, db.StatusList.purpose, db.StatusList.url))
    return [
        StatusList(
            id=str(item.id),
            url=item.url,
            purpose=item.purpose,
            size=item.size,
            used=item.next_index,
            set=by_list.get(item.id, {}).get(SET_WHEN[item.purpose], 0),
            updated_at=item.updated_at,
        )
        for item in lists
    ]
