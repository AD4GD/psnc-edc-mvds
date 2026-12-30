"""Appointed roles (core 1.3, 9.2, 11.2): appointment, review and end."""
from typing import Optional

from api.v2 import db
from api.v2.clock import now
from api.v2.errors import conflict, invalid, not_found
from api.v2.ids import parse_id
from api.v2.paging import Paging, fetch_page
from api.v2.profile import profile
from api.v2.schemas import AppointedRole, Appointment, AppointmentEnd, FirstIssuer, NewAppointment, Page, Session
from api.v2.services import audit, lifecycle, participants
from api.v2.services.applications import CHECK_IDS
from api.v2.services.issuing import add_months
from sqlalchemy import case, false, select
from sqlalchemy.ext.asyncio import AsyncSession

ROLE_ORDER = {"issuer": 0, "sharedServiceOperator": 1, "hostingProvider": 2, "communityRegistration": 3}

to_api = participants.appointment_to_api


async def list_appointments(
    session: AsyncSession, caller: Session, page: Paging, participant_id: Optional[str], status: Optional[str]
) -> Page[Appointment]:
    statement = select(db.Appointment).join(db.Participant, db.Participant.id == db.Appointment.participant_id)
    if not caller.has_role("governingAuthority"):
        own = parse_id(caller.participant_id or "")
        statement = statement.where(db.Appointment.participant_id == own if own else false())
    if participant_id:
        statement = statement.where(db.Appointment.participant_id == parse_id(participant_id))
    if status:
        statement = statement.where(db.Appointment.status == status)
    order = case(ROLE_ORDER, value=db.Appointment.role), db.Participant.legal_name, db.Appointment.id
    rows, total = await fetch_page(session, statement.order_by(*order), page)
    return Page[Appointment](items=[to_api(a) for a in rows], total=total)


async def _load(session: AsyncSession, appointment_id: str) -> db.Appointment:
    pid = parse_id(appointment_id)
    statement = select(db.Appointment).where(db.Appointment.id == pid).with_for_update(of=db.Appointment).execution_options(populate_existing=True)
    found = pid and (await session.scalars(statement)).unique().first()
    if not found:
        raise not_found("Appointment not found.")
    return found


def _next_review():
    return add_months(now(), profile().timing.appointed_role_review.value)


async def appoint(session: AsyncSession, caller: Session, body: NewAppointment) -> Appointment:
    participant = await lifecycle.load_participant(session, body.participant_id, for_update=True)
    if participant.status != "active":
        raise conflict("status", "Only an active participant can be appointed.")
    appointment = new_appointment(participant, body)
    session.add(appointment)
    await session.flush()
    audit.record(session, caller, "appointment.created", appointment.id, f"{body.role} for {participant.did}")
    await session.commit()
    return to_api(appointment)


def new_appointment(participant: db.Participant, body: NewAppointment | FirstIssuer, role: AppointedRole | None = None) -> db.Appointment:
    p, role = profile(), role or body.role
    if not body.baseline_verified or not body.role_requirements_verified:
        raise invalid(
            "The security baseline (13.2) and the requirements of the role must be verified before the appointment (1.3).", code="unverified"
        )
    if participant.assurance_level != "substantial" and any(r.applies_to == role and r.level == "substantial" for r in p.assurance_levels):
        raise invalid("The profile requires substantial assurance for this role (P6); the participant was admitted at basic level.", code="assurance")
    scope = body.scope.model_copy()
    if role == "issuer" and (not scope.credential_types or not (scope.population or "").strip()):
        raise invalid("An issuer is appointed for credential types and a population (9.2).", code="scope")
    if role != "issuer":
        scope.members_only = None
    if role == "communityRegistration":
        if not p.community_registration.enabled:
            raise conflict("notEnabled", "The profile does not provide for community registration (P26).")
        # An appointment may add checks to those the profile has the issuer repeat, but not drop one (P26).
        stated = {*(scope.repeated_checks or []), *p.community_registration.repeated_checks}
        scope.repeated_checks = [check for check in CHECK_IDS if check in stated]
    if role == "sharedServiceOperator" and not (scope.service or "").strip():
        raise invalid("Name the shared service.", code="scope")
    if body.valid_until <= now():
        raise invalid("The end of the appointment must be in the future.")
    return db.Appointment(
        participant_id=participant.id,
        role=role,
        scope=scope.model_dump(mode="json", by_alias=True),
        appointed_at=now(),
        valid_until=body.valid_until,
        next_review_at=_next_review(),
        baseline_verified=True,
        role_requirements_verified=True,
        status="active",
        participant=participant,
    )


async def review(session: AsyncSession, caller: Session, appointment_id: str, note: Optional[str]) -> Appointment:
    appointment = await _load(session, appointment_id)
    if appointment.status == "ended":
        raise conflict("ended", "The appointment has ended.")
    appointment.last_reviewed_at = now()
    appointment.next_review_at = _next_review()
    if note:
        appointment.status_reason = note
    audit.record(session, caller, "appointment.reviewed", appointment.id, note)
    await session.commit()
    return to_api(appointment)


async def _end(session: AsyncSession, caller: Session, appointment: db.Appointment, status: str, reason: str) -> Appointment:
    if appointment.status == "ended":
        raise conflict("ended", "The appointment has already ended.")
    appointment.status = status
    appointment.status_reason = reason
    audit.record(session, caller, f"appointment.{status}", appointment.id, reason)
    await session.commit()
    return to_api(appointment)


async def end(session: AsyncSession, caller: Session, appointment_id: str, body: AppointmentEnd) -> Appointment:
    appointment = await _load(session, appointment_id)
    if appointment.status != "ended" and not body.reason.strip():
        raise invalid("State the reason.", code="reasonRequired")
    return await _end(session, caller, appointment, body.status, body.reason)


async def relinquish(session: AsyncSession, caller: Session, appointment_id: str, reason: Optional[str]) -> Appointment:
    appointment = await _load(session, appointment_id)
    participants.assert_own(caller, str(appointment.participant_id))
    stated = f"Relinquished by the holder: {reason}" if (reason or "").strip() else "Relinquished by the holder (3.6)."
    return await _end(session, caller, appointment, "ended", stated)
