"""Issuing credentials (core 10): who issues, with which claims, and the record of what was issued."""
import asyncio
import calendar
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4

from api.core.logging_config import setup_logging
from api.v2 import db
from api.v2.clock import now
from api.v2.credentials import status_list, vc_jwt
from api.v2.errors import forbidden
from api.v2.identities import Identity, governing_authority, governing_authority_name, issuer_service
from api.v2.ids import parse_id
from api.v2.profile import profile
from api.v2.schemas import Session
from api.v2.services import roles, status_lists
from sqlalchemy.ext.asyncio import AsyncSession

logger = setup_logging()

MEMBERSHIP = "MembershipCredential"
FRAMEWORK_CREDENTIALS = (MEMBERSHIP, "FederatedCatalogCredential", "DelegationCredential", "AccessAuthorizationCredential")


class IssuanceUnavailable(Exception):
    """Nobody can issue the credential at present. Logged for the operator, not shown to the applicant."""


@dataclass(frozen=True)
class Issuer:
    # None for the governing authority, which is not a participant.
    participant_id: Optional[UUID]
    name: str
    identity: Identity


def add_months(start: datetime, months: int) -> datetime:
    month = start.month - 1 + months
    year, month = start.year + month // 12, month % 12 + 1
    return start.replace(year=year, month=month, day=min(start.day, calendar.monthrange(year, month)[1]))


def _covers(appointment: db.Appointment, organisation_id: Optional[UUID], member_of_id: Optional[UUID]) -> bool:
    """Whether the appointment's population includes an organisation (9.2, P8)."""
    return not appointment.scope.get("membersOnly") or appointment.participant_id in (organisation_id, member_of_id)


async def assert_covered(session: AsyncSession, caller: Session, member_of_id: Optional[UUID]) -> None:
    """The caller's issuer checks and decides only on the population it is appointed for (9.2)."""
    own = parse_id(caller.issuer_id or "")
    held = (await session.scalars(roles.in_effect("issuer", own))).unique().all() if own else []
    if not any(_covers(a, None, member_of_id) for a in held):
        raise forbidden("The appointment of your issuer covers only the members of its own organisation (9.2, P8).", code="outOfScope")


async def issuer_for(session: AsyncSession, credential_type: str, holder: db.Participant) -> Issuer:
    """The appointed issuer that this hub signs for, within the scope of its appointment (9.2, 9.3)."""
    service = issuer_service()
    appointments = (await session.scalars(roles.in_effect("issuer").where(db.Appointment.participant.has(db.Participant.did == service.did)))).unique()
    appointed = next(
        (a for a in appointments if credential_type in (a.scope.get("credentialTypes") or []) and _covers(a, holder.id, holder.member_of_id)), None
    )
    if appointed is None:
        raise IssuanceUnavailable(f"No active issuer with the DID {service.did} is appointed for {credential_type} (9.3).")
    # An issuer must not issue its own MembershipCredential (1.2).
    if holder.id == appointed.participant_id and credential_type == MEMBERSHIP:
        return Issuer(None, governing_authority_name(), governing_authority())
    return Issuer(appointed.participant_id, appointed.participant.legal_name, service)


def offered_types() -> list[str]:
    """The types that the hub issues to participants under this profile."""
    p = profile()
    types = [MEMBERSHIP]
    if p.delegation.enabled:
        types.append("DelegationCredential")
    if p.access_authorization.enabled and "credential" in p.access_authorization.mechanisms:
        types.append("AccessAuthorizationCredential")
    return types


def membership_claims(holder: db.Participant) -> dict:
    p = profile()
    claims = {
        "id": holder.did,
        "legalName": holder.legal_name,
        "legalIdentifier": {"type": holder.identifier_type, "value": holder.identifier_value},
        "country": holder.country,
        "dataSpace": p.data_space.id,
        "profileVersion": p.profile_version,
        "assuranceLevel": holder.assurance_level,
    }
    if holder.member_of:
        claims["memberOf"] = holder.member_of.did
    return claims


async def issue(
    session: AsyncSession,
    credential_type: str,
    holder: db.Participant,
    claims: dict,
    *,
    application_id: Optional[UUID] = None,
    replaces: Optional[db.Credential] = None,
    valid_until: Optional[datetime] = None,
) -> db.Credential:
    """Signs a credential and records it in the caller's transaction, which commits it. It is valid
    for the period of a membership unless whoever it rests on set an end."""
    issuer = await issuer_for(session, credential_type, holder)
    entries = await status_lists.allocate(session, issuer.identity)
    credential_id = uuid4()
    issued_at = now().replace(microsecond=0)
    valid_until = valid_until or add_months(issued_at, profile().timing.membership_validity.value)
    credential = vc_jwt.build(
        credential_type=credential_type,
        issuer_did=issuer.identity.did,
        subject=claims,
        valid_from=issued_at,
        valid_until=valid_until,
        status=[status_list.entry(e.status_list.url, e.purpose, e.position) for e in entries],
        credential_id=f"urn:uuid:{credential_id}",
    )
    issued = await asyncio.to_thread(vc_jwt.sign, credential, issuer.identity.signer, issued_at)
    record = db.Credential(
        id=credential_id,
        type=credential_type,
        holder_id=holder.id,
        holder_did=holder.did,
        issuer_id=issuer.participant_id,
        issuer_did=issuer.identity.did,
        issuer_name=issuer.name,
        application_id=application_id,
        issued_at=issued_at,
        valid_from=issued_at,
        valid_until=valid_until,
        status="valid",
        claims=claims,
        replaces_id=replaces.id if replaces else None,
        delivery="pending",
        jwt=issued.jwt,
        jwt_sha256=issued.sha256,
        status_entries=entries,
    )
    session.add(record)
    await session.flush()
    return record


async def issue_membership(
    session: AsyncSession, holder: db.Participant, *, application_id: Optional[UUID] = None, replaces: Optional[db.Credential] = None
) -> db.Credential:
    return await issue(session, MEMBERSHIP, holder, membership_claims(holder), application_id=application_id, replaces=replaces)


@contextmanager
def refused_out_of_scope(credential_type: str):
    """For the endpoints whose caller has to learn at once that no credential can be issued."""
    try:
        yield
    except IssuanceUnavailable as e:
        logger.error(f"No {credential_type} issued: {e}")
        raise forbidden(f"The issuer is not appointed for {credential_type} (9.3).", code="outOfScope")
