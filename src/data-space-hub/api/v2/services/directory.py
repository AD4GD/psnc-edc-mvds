"""The public pages: participant directory (11.1), operators (11.2) and trusted issuer list (9.3)."""
from typing import Optional

from api.v2 import db
from api.v2.clock import now
from api.v2.errors import not_found
from api.v2.ids import parse_id
from api.v2.paging import Paging, contains, fetch_page
from api.v2.profile import profile
from api.v2.schemas import (
    BlockedDid,
    DirectoryEntry,
    DirectoryMemberOf,
    DirectorySummary,
    OperatorEntry,
    Page,
    TrustedIssuerEntry,
    TrustedIssuerList,
)
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

LISTED_STATUSES = ("active", "suspended", "withdrawing")
ROLE_ORDER = ("issuer", "hostingProvider", "sharedServiceOperator", "communityRegistration")
ACCESS_REQUEST_SERVICE = "Access requests"
SERVICE_NAMES = {"issuer": "Issuer service", "hostingProvider": "Hosting"}


def _listed():
    return select(db.Participant).where(db.Participant.listed_since.is_not(None), db.Participant.status.in_(LISTED_STATUSES))


def _active_roles(participant: db.Participant) -> list[str]:
    held = {a.role for a in participant.appointments if a.status == "active" and a.valid_until > now()}
    return [role for role in ROLE_ORDER if role in held]


def directory_entry(participant: db.Participant) -> DirectoryEntry:
    member_of = participant.member_of
    return DirectoryEntry(
        participant_id=str(participant.id),
        did=participant.did or "",
        name=participant.legal_name,
        country=participant.country,
        entity_type=participant.entity_type,
        connector_endpoint=participant.dsp_endpoint,
        member_of=DirectoryMemberOf(participant_id=str(member_of.id), name=member_of.legal_name) if member_of else None,
        roles=_active_roles(participant),
        listed_since=participant.listed_since,
    )


async def list_directory(
    session: AsyncSession, page: Paging, q: Optional[str], country: Optional[str], entity_type: Optional[str]
) -> Page[DirectoryEntry]:
    statement = _listed()
    if q:
        statement = statement.where(or_(contains(db.Participant.legal_name, q), contains(db.Participant.did, q)))
    if country:
        statement = statement.where(db.Participant.country == country)
    if entity_type:
        statement = statement.where(db.Participant.entity_type == entity_type)
    rows, total = await fetch_page(session, statement.order_by(db.Participant.legal_name, db.Participant.id), page)
    return Page[DirectoryEntry](items=[directory_entry(p) for p in rows], total=total)


async def get_directory_entry(session: AsyncSession, participant_id: str) -> DirectoryEntry:
    pid = parse_id(participant_id)
    participant = pid and (await session.scalars(_listed().where(db.Participant.id == pid))).first()
    if not participant:
        raise not_found("Not listed in the directory.")
    return directory_entry(participant)


async def directory_summary(session: AsyncSession) -> DirectorySummary:
    listed = (await session.scalars(_listed())).unique().all()
    return DirectorySummary(
        participants=len(listed),
        natural_persons=sum(1 for p in listed if p.entity_type == "naturalPerson"),
        communities=sum(1 for p in listed if "communityRegistration" in _active_roles(p)),
        countries=sorted({p.country for p in listed}),
    )


async def list_operators(session: AsyncSession) -> list[OperatorEntry]:
    appointments = (
        await session.scalars(
            select(db.Appointment)
            .where(db.Appointment.status == "active", db.Appointment.valid_until > now(), db.Appointment.role != "communityRegistration")
            .order_by(db.Appointment.appointed_at, db.Appointment.id)
        )
    ).unique().all()
    return [
        OperatorEntry(
            participant_id=str(a.participant_id),
            role=a.role,
            service=SERVICE_NAMES.get(a.role) or a.scope.get("service") or "Shared service",
            operator=a.participant.legal_name,
            did=a.participant.did or "",
            since=a.appointed_at,
        )
        for a in appointments
        if profile().access_authorization.enabled or a.scope.get("service") != ACCESS_REQUEST_SERVICE
    ]


async def published_trusted_issuer_list(session: AsyncSession) -> TrustedIssuerList:
    latest = (await session.scalars(select(db.TrustedIssuerListVersion).order_by(db.TrustedIssuerListVersion.version.desc()).limit(1))).first()
    if not latest:
        raise not_found("The governing authority has not published the trusted issuer list yet (9.3).", code="notPublished")
    return TrustedIssuerList(
        version=latest.version,
        published_at=latest.published_at,
        signed_by=latest.signed_by,
        issuers=[TrustedIssuerEntry.model_validate(e) for e in latest.issuers],
        block_list=[BlockedDid.model_validate(b) for b in latest.block_list],
    )

