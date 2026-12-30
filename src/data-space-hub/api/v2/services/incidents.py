"""Security incidents that participants report (core 5.1)."""
from typing import Optional

from api.v2 import db
from api.v2.clock import now
from api.v2.errors import conflict, invalid, not_found
from api.v2.ids import parse_id
from api.v2.paging import Paging, fetch_page
from api.v2.schemas import Incident, NewIncident, Page, Session
from api.v2.services import participants
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def to_api(i: db.Incident) -> Incident:
    return Incident(
        id=str(i.id),
        participant_id=str(i.participant_id),
        participant_name=i.participant.legal_name,
        category=i.category,
        description=i.description,
        aware_since=i.aware_since,
        reported_at=i.reported_at,
        affects_others=i.affects_others,
        status=i.status,
        report=i.report,
        closed_at=i.closed_at,
    )


async def list_incidents(session: AsyncSession, caller: Session, page: Paging, participant_id: Optional[str], status: Optional[str]) -> Page[Incident]:
    statement = select(db.Incident)
    if not caller.has_role("governingAuthority"):
        statement = statement.where(participants.acting_for(caller, db.Incident))
    if participant_id:
        statement = statement.where(db.Incident.participant_id == parse_id(participant_id))
    if status:
        statement = statement.where(db.Incident.status == status)
    rows, total = await fetch_page(session, statement.order_by(db.Incident.reported_at.desc(), db.Incident.id), page)
    return Page[Incident](items=[to_api(i) for i in rows], total=total)


async def report(session: AsyncSession, caller: Session, body: NewIncident) -> Incident:
    participant = await participants.load_represented(session, caller, body.participant_id or caller.participant_id or "")
    if not body.description.strip():
        raise invalid("Describe the incident.")
    incident = db.Incident(
        participant_id=participant.id,
        category=body.category,
        description=body.description,
        aware_since=body.aware_since,
        affects_others=body.affects_others,
        reported_at=now(),
        reported_by_user_id=caller.user.id,
        status="reported",
        participant=participant,
    )
    session.add(incident)
    await session.commit()
    return to_api(incident)


async def close(session: AsyncSession, caller: Session, incident_id: str, written_report: str) -> Incident:
    pid = parse_id(incident_id)
    incident = pid and (await session.scalars(select(db.Incident).where(db.Incident.id == pid).with_for_update())).first()
    if not incident:
        raise not_found("Incident not found.")
    if incident.status == "closed":
        raise conflict("closed", "The incident is already closed.")
    if not written_report.strip():
        raise invalid("Each incident is closed with a brief written report (5.1).")
    incident.status = "closed"
    incident.report = written_report
    incident.closed_at = now()
    incident.closed_by_user_id = caller.user.id
    await session.commit()
    return to_api(incident)
