"""Communities that register their members through their own platform (core 3.4, P26)."""
from typing import Optional

from api.v2 import db
from api.v2.clock import add_working_days, now
from api.v2.errors import conflict, forbidden, invalid, not_found
from api.v2.identities import public_url
from api.v2.ids import parse_id, slug
from api.v2.paging import Paging, contains, fetch_page
from api.v2.profile import accession_agreement, profile
from api.v2.schemas import (
    ApplicantData,
    CommunityInterfaceInfo,
    CommunityMember,
    CommunityRegistration,
    CommunityRegistrationResult,
    CommunitySummary,
    HostedRegistration,
    Page,
    Session,
)
from api.v2.services import applications, lifecycle, participants, roles, setup
from api.v2.services.credentials import effective_status
from api.v2.services.issuing import MEMBERSHIP
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

ONBOARDING = ("application", "verification", "decision", "setup", "issuance", "testing")


def _assert_community(caller: Session, community_id: str) -> None:
    if not caller.has_role("community") or caller.community_id != community_id:
        raise forbidden("Only the community itself may do this.")


def _assert_reader(caller: Session, community_id: str) -> None:
    if not caller.has_role("governingAuthority"):
        _assert_community(caller, community_id)


async def _appointment(session: AsyncSession, community_id: str) -> Optional[db.Appointment]:
    pid = parse_id(community_id)
    held = (await session.scalars(roles.in_effect("communityRegistration", pid))).unique().all() if pid else []
    return held[-1] if held else None


def _repeated_checks(appointment: db.Appointment) -> list[str]:
    repeated = appointment.scope.get("repeatedChecks")
    return profile().community_registration.repeated_checks if repeated is None else repeated


# ── Members ───────────────────────────────────────────────────────


async def _membership_status(session: AsyncSession, apps: list[db.Application]) -> dict:
    """The status of each member's latest MembershipCredential."""
    holders = [a.participant.id for a in apps if a.participant]
    issued = select(db.Credential).where(db.Credential.holder_id.in_(holders), db.Credential.type == MEMBERSHIP).order_by(db.Credential.issued_at)
    return {c.holder_id: effective_status(c) for c in (await session.scalars(issued)).unique()}


def _member(app: db.Application, memberships: dict) -> CommunityMember:
    participant = app.participant
    return CommunityMember(
        application_id=str(app.id),
        participant_id=str(participant.id) if participant else None,
        name=app.legal_name,
        entity_type=app.entity_type,
        legal_identifier=participants.identifier_of(app),
        country=app.country,
        stage=app.stage,
        participant_status=participant.status if participant else None,
        credential_status=memberships.get(participant.id) if participant else None,
        hosted=(app.setup or {}).get("mode") == "hosted",
        registered_at=app.submitted_at,
    )


def _registered_by(community_id: str):
    return db.Application.source == "community", db.Application.community_id == parse_id(community_id)


async def list_members(session: AsyncSession, caller: Session, community_id: str, page: Paging, q: Optional[str]) -> Page[CommunityMember]:
    _assert_reader(caller, community_id)
    statement = select(db.Application).where(*_registered_by(community_id))
    if q:
        columns = db.Application.legal_name, db.Application.reference, db.Application.identifier_value
        statement = statement.where(or_(*(contains(column, q) for column in columns)))
    rows, total = await fetch_page(session, statement.order_by(db.Application.submitted_at.desc(), db.Application.id), page)
    memberships = await _membership_status(session, rows)
    return Page[CommunityMember](items=[_member(a, memberships) for a in rows], total=total)


async def summary(session: AsyncSession, caller: Session, community_id: str) -> CommunitySummary:
    _assert_reader(caller, community_id)
    registered = select(func.count()).select_from(db.Application).where(*_registered_by(community_id))
    active = registered.join(db.Participant, db.Participant.application_id == db.Application.id).where(db.Participant.status == "active")
    return CommunitySummary(
        registered=await session.scalar(registered),
        active_participants=await session.scalar(active),
        natural_persons=await session.scalar(active.where(db.Application.entity_type == "naturalPerson")),
        onboarding=await session.scalar(registered.where(db.Application.stage.in_(ONBOARDING))),
    )


async def interface(session: AsyncSession, caller: Session, community_id: str) -> CommunityInterfaceInfo:
    _assert_reader(caller, community_id)
    appointment = await _appointment(session, community_id)
    if not appointment:
        raise not_found("The community is not appointed to register members (3.4).", code="notAppointed")
    return CommunityInterfaceInfo(
        community_id=community_id,
        appointment_id=str(appointment.id),
        endpoint=public_url(f"/communities/{community_id}/registrations"),
        client_id=f"community-{slug(appointment.participant.legal_name)}",
        population=appointment.scope.get("population") or "",
        repeated_checks=_repeated_checks(appointment),
    )


async def report_departure(
    session: AsyncSession, caller: Session, community_id: str, participant_id: str, reason: Optional[str]
) -> CommunityMember:
    _assert_reader(caller, community_id)
    participant = await lifecycle.load_participant(session, participant_id, for_update=True)
    if not participant.member_of_id or str(participant.member_of_id) != community_id:
        raise forbidden("This participant was not registered through your community.")
    if participant.status not in ("active", "suspended", "withdrawing"):
        raise conflict("status", "The member is no longer a participant.")
    stated = f"The member left the community (3.4): {reason}" if (reason or "").strip() else "The member left the community (3.4)."
    await lifecycle.publish(session, await lifecycle.end_participation(session, participant, "withdrawn", stated))
    application_id = str(participant.application_id)
    await session.commit()
    app = await applications.load(session, application_id)
    return _member(app, await _membership_status(session, [app]))


# ── Registrations ─────────────────────────────────────────────────


async def register(session: AsyncSession, caller: Session, community_id: str, body: CommunityRegistration) -> CommunityRegistrationResult:
    if not profile().community_registration.enabled:
        raise conflict("notEnabled", "The profile does not provide for community registration (P26).")
    _assert_community(caller, community_id)
    appointment = await _appointment(session, community_id)
    if not appointment:
        raise forbidden("The community is not appointed to register members (3.4).", code="notAppointed")
    applicant = ApplicantData(**body.applicant.model_dump(), requested_roles=["participant"], representative_declaration=True)
    applications.validate_applicant(applicant, through_community=True)
    agreement = body.agreement
    if not agreement.acceptance_record.strip():
        raise invalid(
            "The community records the member's explicit acceptance of the accession agreement; "
            "acceptance of the platform's terms of use does not count (3.4).",
            code="acceptance",
        )
    if agreement.version != accession_agreement().version:
        raise conflict("version", "A newer version of the agreement is in force.")
    confirmed = {c.id: c for c in body.confirmed_checks}
    if set(confirmed) != set(applications.ISSUER_CHECKS):
        raise invalid("The community confirms the admission checks it performed (3.4).", code="checks")
    for check in body.confirmed_checks:
        applications.assert_evidence_fits(check.id, check.substantial_evidence)
    if isinstance(body.setup, HostedRegistration):
        requested = await setup.engage_hosting(session, body.setup.hosting_provider_id)
    else:
        requested = body.setup
        await setup.validate_own(session, requested)

    community = appointment.participant
    app = await applications.new_application(session, applicant, community_id=community.id)
    if app.required_assurance == "substantial" and not any(c.substantial_evidence for c in body.confirmed_checks):
        raise invalid(
            "The applicant requires substantial assurance (P6): state whether the community verified a qualified signature or the "
            "signatory's authority in the register (3.2).",
            code="assurance",
        )
    app.agreement_version = agreement.version
    app.agreement_accepted_at = agreement.signed_at
    app.agreement_signed_by = agreement.signed_by
    app.decision_due_at = add_working_days(now(), profile().timing.admission_decision.value)
    app.setup = requested.model_dump(mode="json", by_alias=True)
    repeated = _repeated_checks(appointment)
    for check in app.checks:
        check.repeated_by_issuer = True if check.check_id in repeated else None
        confirmation = confirmed.get(check.check_id)
        if not confirmation:
            continue
        check.confirmed_by = "community"
        if check.check_id not in repeated:
            check.status = "passed"
            check.checked_at = confirmation.checked_at
            check.checked_by = community.legal_name
            check.substantial_evidence = confirmation.substantial_evidence
        applications.add_evidence(app, check.check_id, "communityConfirmation", f"{community.legal_name}: {confirmation.evidence}", caller.user.id)
    recorded = f"Explicit acceptance recorded by {community.legal_name} as {agreement.acceptance_record}."
    applications.add_evidence(app, "agreement", "signedAgreement", recorded, caller.user.id)
    passed = all(applications.check_of(app, check_id).status == "passed" for check_id in applications.ISSUER_CHECKS)
    app.stage = "decision" if passed else "verification"
    session.add(app)
    await session.commit()
    return CommunityRegistrationResult(registration_id=str(app.id), stage=app.stage)


async def get_registration(session: AsyncSession, caller: Session, community_id: str, registration_id: str) -> CommunityRegistrationResult:
    _assert_reader(caller, community_id)
    app = await applications.load(session, registration_id)
    if app.source != "community" or str(app.community_id) != community_id:
        raise not_found("Registration not found.")
    return CommunityRegistrationResult(
        registration_id=str(app.id),
        stage=app.stage,
        did=app.participant.did if app.participant else None,
        credential_id=str(app.credential_id) if app.credential_id else None,
        rejection_reason=app.decision.reason if app.decision and app.decision.outcome == "rejected" else None,
    )
