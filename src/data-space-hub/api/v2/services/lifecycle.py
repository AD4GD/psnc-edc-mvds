"""What rests on a membership and ends with it: credentials, delegations and access authorizations (3.6, 3.7, 10.6).

The functions change the records in the caller's transaction and return the credentials whose status
changed. The caller passes them to `publish` last, as that locks the status lists.
"""
from typing import Iterable, Optional
from uuid import UUID

from api.v2 import db
from api.v2.clock import now
from api.v2.errors import conflict, not_found
from api.v2.ids import parse_id
from api.v2.services import status_lists
from api.v2.services.issuing import MEMBERSHIP
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

LEFT = ("withdrawn", "excluded")
IN_EFFECT = ("active", "pendingEffect")
SUSPENSION = "Suspension of the participant (3.7)."
GRANT_ENDED = "The membership of the provider or the holder was suspended or ended."
DELEGATION_ENDED = "The membership of the delegator or the delegate was suspended or ended."


async def load_participant(session: AsyncSession, participant_id: str | UUID, *, for_update: bool = False) -> db.Participant:
    pid = participant_id if isinstance(participant_id, UUID) else parse_id(participant_id)
    statement = select(db.Participant).where(db.Participant.id == pid).execution_options(populate_existing=True)
    if for_update:
        statement = statement.with_for_update(of=db.Participant)
    found = pid and (await session.scalars(statement)).unique().first()
    if not found:
        raise not_found("Participant not found.")
    return found


async def lock_participants(session: AsyncSession, *participant_ids: UUID) -> list[db.Participant]:
    """Holds off a suspension or an exclusion while something is granted to or by them. What rests on
    participants is locked after them, so that two transactions cannot block each other."""
    locked = {pid: await load_participant(session, pid, for_update=True) for pid in sorted(set(participant_ids))}
    return [locked[pid] for pid in participant_ids]


async def active_participant_by_did(session: AsyncSession, did: str) -> Optional[db.Participant]:
    return (await session.scalars(select(db.Participant).where(db.Participant.did == did, db.Participant.status == "active"))).unique().first()


async def assert_did_free(session: AsyncSession, did: str, participant_id: Optional[UUID] = None) -> None:
    """One DID per participant and data space (9.1), and none that the governing authority blocked (7.3)."""
    if await session.scalar(select(db.BlockedDid.id).where(db.BlockedDid.did == did)):
        raise conflict("blocked", "This DID is on the block list of the data space (7.3).")
    others = select(db.Participant.id).where(db.Participant.did == did, db.Participant.status.not_in(LEFT))
    if participant_id:
        others = others.where(db.Participant.id != participant_id)
    if await session.scalar(others.limit(1)):
        raise conflict("didTaken", "This DID already belongs to another participant (9.1).")


async def has_valid_membership(session: AsyncSession, participant_id: UUID) -> bool:
    membership = select(db.Credential.id).where(
        db.Credential.holder_id == participant_id,
        db.Credential.type == MEMBERSHIP,
        db.Credential.status == "valid",
        db.Credential.valid_until > now(),
    )
    return await session.scalar(membership.limit(1)) is not None


async def is_suspended(session: AsyncSession, participant_id: UUID) -> bool:
    """Also true for a participant that asked to withdraw while it was suspended."""
    suspension = select(db.Measure.id).where(db.Measure.participant_id == participant_id, db.Measure.type == "suspension", db.Measure.state == "open")
    return await session.scalar(suspension.limit(1)) is not None


# ── Credentials ───────────────────────────────────────────────────


def mark(credential: db.Credential, status: str, reason: Optional[str]) -> None:
    credential.status = status
    credential.status_reason = reason
    credential.status_changed_at = now()


async def publish(session: AsyncSession, changed: Iterable[db.Credential]) -> None:
    await status_lists.republish(session, [entry for credential in changed for entry in credential.status_entries])


async def current_credentials(session: AsyncSession, *conditions) -> list[db.Credential]:
    """The unexpired, unrevoked credentials that meet the conditions, locked."""
    held = (
        select(db.Credential)
        .where(db.Credential.status.in_(("valid", "suspended")), db.Credential.valid_until > now(), *conditions)
        .order_by(db.Credential.id)
        .with_for_update(of=db.Credential)
        .execution_options(populate_existing=True)
    )
    return list((await session.scalars(held)).unique())


async def _mark_all(session: AsyncSession, status: str, reason: Optional[str], *conditions) -> list[db.Credential]:
    changed = await current_credentials(session, *conditions)
    for credential in changed:
        mark(credential, status, reason)
    return changed


async def suspend_all(session: AsyncSession, participant_id: UUID) -> list[db.Credential]:
    return await _mark_all(session, "suspended", SUSPENSION, db.Credential.holder_id == participant_id, db.Credential.status == "valid")


async def reinstate_all(session: AsyncSession, participant_id: UUID) -> list[db.Credential]:
    """Only what the participant's suspension suspended: a credential that its issuer suspended stays so."""
    suspended = db.Credential.status == "suspended", db.Credential.status_reason == SUSPENSION
    return await _mark_all(session, "valid", None, db.Credential.holder_id == participant_id, *suspended)


# ── Delegations and access authorizations ─────────────────────────


async def end_authorization(session: AsyncSession, authorization: db.AccessAuthorization, status: str, reason: str) -> list[db.Credential]:
    """With its credential and with every authorization passed on from it."""
    authorization.status = status
    authorization.ended_at = now()
    authorization.reason = reason
    changed = await _mark_all(session, "revoked", reason, db.Credential.id == authorization.id) if authorization.mechanism == "credential" else []
    passed_on = select(db.AccessAuthorization).where(
        db.AccessAuthorization.passed_on_from_id == authorization.id, db.AccessAuthorization.status.in_(IN_EFFECT)
    )
    for derived in (await session.scalars(passed_on)).all():
        changed += await end_authorization(session, derived, "revoked", "The authorization it was passed on from has ended.")
    return changed


async def end_delegation(session: AsyncSession, delegation: db.Delegation, reason: str) -> list[db.Credential]:
    delegation.status = "revoked"
    delegation.reason = reason
    return await _mark_all(session, "revoked", reason, db.Credential.id == delegation.credential_id) if delegation.credential_id else []


async def revoke_grants_of(
    session: AsyncSession, participant_id: UUID, *, authorizations: str = GRANT_ENDED, delegations: str = DELEGATION_ENDED
) -> list[db.Credential]:
    """Everything granted by or to the participant."""
    changed = []
    granted = select(db.AccessAuthorization).where(
        db.AccessAuthorization.status.in_(IN_EFFECT),
        or_(db.AccessAuthorization.provider_id == participant_id, db.AccessAuthorization.consumer_id == participant_id),
    )
    for authorization in (await session.scalars(granted.order_by(db.AccessAuthorization.id))).all():
        if authorization.status in IN_EFFECT:
            changed += await end_authorization(session, authorization, "revoked", authorizations)
    delegated = select(db.Delegation).where(
        db.Delegation.status.in_(("requested", "active")),
        or_(db.Delegation.delegator_id == participant_id, db.Delegation.delegate_id == participant_id),
    )
    for delegation in (await session.scalars(delegated.order_by(db.Delegation.id))).all():
        changed += await end_delegation(session, delegation, delegations)
    return changed


async def what_rested_on(session: AsyncSession, credential: db.Credential) -> list[db.Credential]:
    """An authorization or a delegation ends with its credential, and all grants end with the membership."""
    changed = []
    reason = credential.status_reason or "The credential was revoked."
    if credential.status == "revoked":
        authorization = await session.get(db.AccessAuthorization, credential.id)
        if authorization and authorization.mechanism == "credential" and authorization.status in IN_EFFECT:
            changed += await end_authorization(session, authorization, "revoked", reason)
        delegation = select(db.Delegation).where(db.Delegation.credential_id == credential.id, db.Delegation.status == "active")
        for rested in (await session.scalars(delegation)).all():
            changed += await end_delegation(session, rested, reason)
    if credential.type == MEMBERSHIP and not await has_valid_membership(session, credential.holder_id):
        changed += await revoke_grants_of(session, credential.holder_id)
    return changed


# ── Participation ─────────────────────────────────────────────────


async def end_participation(session: AsyncSession, participant: db.Participant, status: str, reason: str) -> list[db.Credential]:
    """Agreements already concluded are not touched: they bind for their term (3.6)."""
    changed = await _mark_all(session, "revoked", reason, db.Credential.holder_id == participant.id)
    changed += await revoke_grants_of(session, participant.id)
    participant.status = status
    participant.listed_since = None
    held = select(db.Appointment).where(db.Appointment.participant_id == participant.id, db.Appointment.status != "ended")
    for appointment in (await session.scalars(held)).unique():
        appointment.status = "ended"
        appointment.status_reason = reason
    return changed
