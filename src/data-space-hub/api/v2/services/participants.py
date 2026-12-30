"""Participants after their admission (core 3.5, 3.6): registered data, connector and withdrawal."""
from datetime import timedelta
from typing import Optional
from uuid import UUID

from api.core.logging_config import setup_logging
from api.v2 import db
from api.v2 import did as dids
from api.v2.clock import now
from api.v2.errors import conflict, forbidden, invalid, not_found
from api.v2.ids import parse_id
from api.v2.outbound import is_permitted_url
from api.v2.paging import Paging, contains, fetch_page
from api.v2.profile import profile
from api.v2.schemas import (
    Appointment,
    ChangeRequest,
    ConformanceResult,
    ConnectorEndpoints,
    Contact,
    DidChallenge,
    HostingReference,
    LegalIdentifier,
    Page,
    Participant,
    ParticipantReference,
    RegisteredDataChange,
    RegisteredDataChangeInput,
    RequestDecision,
    Session,
    Withdrawal,
    WithdrawalInput,
)
from api.v2.services import applications, delivery, did_proof, issuing, lifecycle, notices
from api.v2.services.conformance import ConformanceTester, subject_of, tested
from api.v2.services.providers import Mailer
from api.v2.wallets import Wallets
from sqlalchemy import false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = setup_logging()

ADMITTED = ("active", "suspended")
WITHDRAWAL = "Withdrawal of the participant (3.6)."
REPLACED = "Replaced after a change of registered data (10.4)."


# ── Reading ───────────────────────────────────────────────────────


def appointment_to_api(a: db.Appointment) -> Appointment:
    return Appointment(
        id=str(a.id),
        participant_id=str(a.participant_id),
        organisation_name=a.participant.legal_name,
        did=a.participant.did or "",
        role=a.role,
        scope=a.scope,
        appointed_at=a.appointed_at,
        valid_until=a.valid_until,
        next_review_at=a.next_review_at,
        last_reviewed_at=a.last_reviewed_at,
        baseline_verified=a.baseline_verified,
        role_requirements_verified=a.role_requirements_verified,
        status=a.status,
        status_reason=a.status_reason,
    )


def identifier_of(p: db.Participant | db.Application) -> LegalIdentifier:
    return LegalIdentifier(type=p.identifier_type, value=p.identifier_value, register_name=p.identifier_register)


def to_api(p: db.Participant) -> Participant:
    community, host = p.member_of, p.hosting_provider
    return Participant(
        id=str(p.id),
        did=p.did or "",
        entity_type=p.entity_type,
        legal_name=p.legal_name,
        legal_identifier=identifier_of(p),
        country=p.country,
        contact=Contact.model_validate(p.contact),
        assurance_level=p.assurance_level,
        public_administration=p.public_administration,
        status=p.status,
        member_of=ParticipantReference(participant_id=str(community.id), name=community.legal_name, did=community.did or "") if community else None,
        connector=ConnectorEndpoints(dsp_endpoint=p.dsp_endpoint, credential_service=p.credential_service or "") if p.dsp_endpoint else None,
        hosting=HostingReference(provider_id=str(host.id), provider_name=host.legal_name) if host else None,
        access_mechanism=p.access_mechanism,
        appointments=[appointment_to_api(a) for a in p.appointments],
        withdrawal=(
            Withdrawal(requested_at=p.withdrawal_requested_at, effective_at=p.withdrawal_effective_at, reason=p.withdrawal_reason)
            if p.withdrawal_effective_at
            else None
        ),
        application_id=str(p.application_id) if p.application_id else None,
        admitted_at=p.admitted_at,
        listed_since=p.listed_since,
        last_conformance=p.last_conformance,
    )


def _is_own(caller: Session, participant_id: str) -> bool:
    return caller.has_role("participant") and caller.participant_id == participant_id


def assert_own(caller: Session, participant_id: str) -> None:
    if not _is_own(caller, participant_id):
        raise forbidden("You may only act on your own participant.")


def acts_for(caller: Session, participant: db.Participant) -> bool:
    """The participant itself or, for a member registered through a community, that community (3.5)."""
    through_community = caller.has_role("community") and participant.member_of_id is not None and str(participant.member_of_id) == caller.community_id
    return through_community or _is_own(caller, str(participant.id))


def acting_for(caller: Session, table):
    """The same rule as a condition on a query for records of a participant."""
    sides = []
    if caller.has_role("participant") and parse_id(caller.participant_id or ""):
        sides.append(table.participant_id == parse_id(caller.participant_id))
    if caller.has_role("community") and parse_id(caller.community_id or ""):
        sides.append(table.participant.has(db.Participant.member_of_id == parse_id(caller.community_id)))
    return or_(*sides) if sides else false()


async def load_represented(session: AsyncSession, caller: Session, participant_id: str, *, for_update: bool = False) -> db.Participant:
    if not caller.has_role("community"):
        assert_own(caller, participant_id)
    participant = await lifecycle.load_participant(session, participant_id, for_update=for_update)
    if not acts_for(caller, participant):
        raise forbidden("You may only act on your own participant or on a member of your community.")
    return participant


async def list_participants(
    session: AsyncSession, caller: Session, page: Paging, statuses: Optional[list[str]], member_of: Optional[str], q: Optional[str]
) -> Page[Participant]:
    statement = select(db.Participant)
    if not caller.has_role("governingAuthority", "issuer"):
        visible = []
        if caller.has_role("participant") and parse_id(caller.participant_id or ""):
            visible.append(db.Participant.id == parse_id(caller.participant_id))
        if caller.has_role("community") and parse_id(caller.community_id or ""):
            visible.append(db.Participant.member_of_id == parse_id(caller.community_id))
        statement = statement.where(or_(*visible) if visible else false())
    if statuses:
        statement = statement.where(db.Participant.status.in_(statuses))
    if member_of:
        statement = statement.where(db.Participant.member_of_id == parse_id(member_of))
    if q:
        columns = db.Participant.legal_name, db.Participant.did, db.Participant.identifier_value
        statement = statement.where(or_(*(contains(column, q) for column in columns)))
    rows, total = await fetch_page(session, statement.order_by(db.Participant.legal_name, db.Participant.id), page)
    return Page[Participant](items=[to_api(p) for p in rows], total=total)


async def get_participant(session: AsyncSession, caller: Session, participant_id: str) -> Participant:
    if caller.has_role("governingAuthority", "issuer"):
        return to_api(await lifecycle.load_participant(session, participant_id))
    return to_api(await load_represented(session, caller, participant_id))


async def saved(session: AsyncSession, participant: db.Participant) -> Participant:
    participant_id = participant.id
    await session.commit()
    return to_api(await lifecycle.load_participant(session, participant_id))


# ── Contact, connector and conformance ────────────────────────────


async def update_contact(session: AsyncSession, caller: Session, participant_id: str, body: Contact) -> Participant:
    participant = await load_represented(session, caller, participant_id, for_update=True)
    if not body.name.strip() or "@" not in body.email:
        raise invalid("Name and email are required.")
    participant.contact = body.model_dump(exclude_none=True)
    return await saved(session, participant)


async def update_connector(session: AsyncSession, caller: Session, participant_id: str, body: ConnectorEndpoints) -> Participant:
    participant = await load_represented(session, caller, participant_id, for_update=True)
    if participant.hosting_provider_id:
        raise conflict("hosted", "The hosting provider manages the endpoints of a hosted participant (9.5).")
    if not is_permitted_url(body.dsp_endpoint) or not is_permitted_url(body.credential_service):
        raise invalid("Endpoints must be HTTPS URLs (13.2).")
    participant.dsp_endpoint = body.dsp_endpoint
    participant.credential_service = body.credential_service
    return await saved(session, participant)


async def run_conformance_test(session: AsyncSession, caller: Session, participant_id: str, tester: ConformanceTester) -> ConformanceResult:
    subject = subject_of(await load_represented(session, caller, participant_id))
    result = await tested(session, tester, subject)
    participant = await lifecycle.load_participant(session, participant_id, for_update=True)
    participant.last_conformance = result.model_dump(mode="json", by_alias=True)
    # The first issuer is admitted without a test, as nobody could run one, and is listed after it passes (3.3).
    if result.passed and participant.status == "active" and not participant.listed_since:
        participant.listed_since = result.ran_at
    await session.commit()
    return result


# ── Changes of registered data (3.5, 10.4) ────────────────────────


def _change_to_api(c: db.ChangeRequest) -> ChangeRequest:
    return ChangeRequest(
        id=str(c.id),
        participant_id=str(c.participant_id),
        participant_name=c.participant.legal_name,
        changes=c.changes,
        previous=c.previous,
        requested_at=c.requested_at,
        status=c.status,
        decided_at=c.decided_at,
        reason=c.reason,
        new_credential_id=str(c.new_credential_id) if c.new_credential_id else None,
    )


async def list_changes(
    session: AsyncSession, caller: Session, page: Paging, participant_id: Optional[str], status: Optional[str]
) -> Page[ChangeRequest]:
    statement = select(db.ChangeRequest)
    if not caller.has_role("issuer", "governingAuthority"):
        statement = statement.where(acting_for(caller, db.ChangeRequest))
    if participant_id:
        statement = statement.where(db.ChangeRequest.participant_id == parse_id(participant_id))
    if status:
        statement = statement.where(db.ChangeRequest.status == status)
    rows, total = await fetch_page(session, statement.order_by(db.ChangeRequest.requested_at.desc(), db.ChangeRequest.id), page)
    return Page[ChangeRequest](items=[_change_to_api(c) for c in rows], total=total)


async def _assert_new_did(session: AsyncSession, participant: db.Participant, did: str) -> None:
    if participant.hosting_provider_id:
        raise conflict("hosted", "The DID of a hosted participant is changed by moving to another provider (9.5).")
    if dids.method(did) not in profile().did_methods:
        raise invalid("The DID must use a permitted method (9.1).", code="didMethod")
    if not dids.is_well_formed(did):
        raise invalid(f"{did} is not a valid DID (9.1).")
    await lifecycle.assert_did_free(session, did, participant.id)


async def create_did_challenge(session: AsyncSession, caller: Session, participant_id: str, did: str) -> DidChallenge:
    participant = await load_represented(session, caller, participant_id, for_update=True)
    if participant.status not in ADMITTED:
        raise conflict("status", "Only admitted participants can change their registered data.")
    await _assert_new_did(session, participant, did)
    challenge = await session.get(db.DidChangeChallenge, participant.id) or db.DidChangeChallenge(participant_id=participant.id)
    for field, value in did_proof.new_challenge(did).items():
        setattr(challenge, field, value)
    session.add(challenge)
    await session.commit()
    return did_proof.to_api(challenge)


async def _prove_new_did(session: AsyncSession, participant: db.Participant, did: str, proof: Optional[str], resolver: dids.DidResolver) -> None:
    """Otherwise a participant could have its credential issued to the DID of somebody else (3.2, 9.1)."""
    if not proof:
        raise invalid("Prove control of the new DID: request a challenge and sign it with a key of its DID document (3.2).", code="didProof")
    challenge = await session.get(db.DidChangeChallenge, participant.id)
    if challenge and challenge.did != did:
        raise conflict("noChallenge", "The challenge was requested for another DID. Request a new one.")
    did_proof.assert_current(challenge)
    await did_proof.verify(proof, challenge, resolver)
    await session.delete(challenge)


async def request_change(
    session: AsyncSession, caller: Session, participant_id: str, body: RegisteredDataChangeInput, resolver: dids.DidResolver
) -> ChangeRequest:
    participant = await load_represented(session, caller, participant_id, for_update=True)
    if participant.status not in ADMITTED:
        raise conflict("status", "Only admitted participants can change their registered data.")
    pending = select(db.ChangeRequest.id).where(db.ChangeRequest.participant_id == participant.id, db.ChangeRequest.status == "pending")
    if await session.scalar(pending.limit(1)):
        raise conflict("pending", "A change is already being verified.")

    changes, previous = RegisteredDataChange(), RegisteredDataChange()
    legal_name = (body.legal_name or "").strip()
    if legal_name and legal_name != participant.legal_name:
        changes.legal_name, previous.legal_name = legal_name, participant.legal_name
    if body.country and body.country != participant.country:
        applications.assert_country(body.country)
        changes.country, previous.country = body.country, participant.country
    registered, identifier = identifier_of(participant), body.legal_identifier
    if identifier and identifier.value.strip() and (identifier.type, identifier.value) != (registered.type, registered.value):
        applications.assert_accepted_identifier(participant.entity_type, identifier.type)
        changes.legal_identifier, previous.legal_identifier = identifier, registered
    if body.did and body.did != participant.did:
        await _assert_new_did(session, participant, body.did)
        await _prove_new_did(session, participant, body.did, body.did_proof, resolver)
        changes.did, previous.did = body.did, participant.did
    if changes == RegisteredDataChange():
        raise invalid("Nothing differs from the registered data.", code="noChange")

    request = db.ChangeRequest(
        participant_id=participant.id,
        changes=changes.model_dump(mode="json", by_alias=True),
        previous=previous.model_dump(mode="json", by_alias=True),
        requested_at=now(),
        requested_by_user_id=caller.user.id,
        status="pending",
        did_proof=body.did_proof if changes.did else None,
        participant=participant,
    )
    session.add(request)
    await session.commit()
    return _change_to_api(request)


async def _load_change(session: AsyncSession, change_id: str) -> db.ChangeRequest:
    pid = parse_id(change_id)
    statement = select(db.ChangeRequest).where(db.ChangeRequest.id == pid).with_for_update().execution_options(populate_existing=True)
    found = pid and (await session.scalars(statement)).first()
    if not found:
        raise not_found("Change request not found.")
    return found


async def withdraw_change(session: AsyncSession, caller: Session, change_id: str) -> None:
    request = await _load_change(session, change_id)
    if not acts_for(caller, request.participant):
        raise forbidden("You may only act on your own participant or on a member of your community.")
    if request.status != "pending":
        raise conflict("decided", "The issuer has already decided on this request.")
    await session.delete(request)
    await session.commit()


async def decide_change(
    session: AsyncSession, caller: Session, change_id: str, body: RequestDecision, resolver: dids.DidResolver, wallets: Wallets, mailer: Mailer
) -> ChangeRequest:
    request = await _load_change(session, change_id)
    if request.status != "pending":
        raise conflict("decided", "This request has already been decided.")
    if body.outcome == "rejected" and not (body.reason or "").strip():
        raise invalid("State why the change was not accepted.", code="reasonRequired")
    await issuing.assert_covered(session, caller, request.participant.member_of_id)
    issued: list[UUID] = []
    if body.outcome == "approved":
        participant = await lifecycle.load_participant(session, request.participant_id, for_update=True)
        if participant.status in lifecycle.LEFT:
            raise conflict("status", "The organisation is no longer a participant.")
        issued = await _apply_change(session, participant, RegisteredDataChange.model_validate(request.changes), resolver)
        request.new_credential_id = issued[0]
    request.status = body.outcome
    request.reason = body.reason
    request.decided_at = now()
    request.decided_by_user_id = caller.user.id
    await session.commit()
    for credential_id in issued:
        await delivery.deliver(session, credential_id, wallets)
    decided = await _load_change(session, change_id)
    await notices.change_decided(mailer, decided)
    return _change_to_api(decided)


async def _apply_change(
    session: AsyncSession, participant: db.Participant, changes: RegisteredDataChange, resolver: dids.DidResolver
) -> list[UUID]:
    """The ids of the new credentials, the MembershipCredential first."""
    new_did = changes.did
    if new_did:
        await lifecycle.assert_did_free(session, new_did, participant.id)
        try:
            await resolver.resolve(new_did)
        except dids.DidError as e:
            raise conflict("didUnresolved", str(e))
        participant.did = new_did
    if changes.legal_name:
        participant.legal_name = changes.legal_name
    if changes.country:
        participant.country = changes.country
    if changes.legal_identifier:
        participant.identifier_type = changes.legal_identifier.type
        participant.identifier_value = changes.legal_identifier.value.strip()
        participant.identifier_register = changes.legal_identifier.register_name

    changed = []
    if new_did:
        changed += await lifecycle.revoke_grants_of(
            session,
            participant.id,
            authorizations="The DID of the provider or the holder changed (9.1).",
            delegations="The DID of the delegator or the delegate changed (9.1).",
        )
    held = await lifecycle.current_credentials(session, db.Credential.holder_id == participant.id)
    membership = next((c for c in sorted(held, key=lambda c: c.issued_at, reverse=True) if c.type == issuing.MEMBERSHIP), None)
    with issuing.refused_out_of_scope(issuing.MEMBERSHIP):
        issued = [await issuing.issue_membership(session, participant, application_id=participant.application_id, replaces=membership)]
    replaced = [c for c in held if c.type == issuing.MEMBERSHIP]
    if new_did:
        # The other credentials name the holder by its DID only.
        for old in (c for c in held if c.type != issuing.MEMBERSHIP):
            with issuing.refused_out_of_scope(old.type):
                claims = {**old.claims, "id": new_did}
                issued.append(await issuing.issue(session, old.type, participant, claims, replaces=old, valid_until=old.valid_until))
            replaced.append(old)
    if await lifecycle.is_suspended(session, participant.id):
        for credential in issued:
            lifecycle.mark(credential, "suspended", lifecycle.SUSPENSION)
        changed += issued
    # A credential is never modified: the replaced one is revoked (10.4).
    for old in replaced:
        lifecycle.mark(old, "revoked", REPLACED)
    await lifecycle.publish(session, [*changed, *replaced])
    return [c.id for c in issued]


# ── Withdrawal (3.6) ──────────────────────────────────────────────


async def request_withdrawal(session: AsyncSession, caller: Session, participant_id: str, body: WithdrawalInput) -> Participant:
    participant = await load_represented(session, caller, participant_id, for_update=True)
    if participant.status not in ADMITTED:
        raise conflict("status", "Only a participant can withdraw.")
    notice = profile().timing.withdrawal_notice.value
    # Periods end on a calendar day in UTC.
    if body.effective_at.astimezone(now().tzinfo).date() < (now() + timedelta(days=notice)).date():
        raise invalid(f"The withdrawal takes effect at the earliest after {notice} days' notice (3.6).", code="notice")
    participant.withdrawal_requested_at = now()
    participant.withdrawal_effective_at = body.effective_at
    participant.withdrawal_reason = body.reason
    participant.status = "withdrawing"
    return await saved(session, participant)


async def cancel_withdrawal(session: AsyncSession, caller: Session, participant_id: str) -> Participant:
    participant = await load_represented(session, caller, participant_id, for_update=True)
    if participant.status != "withdrawing" or participant.withdrawal_effective_at <= now():
        raise conflict("status", "No withdrawal is pending.")
    participant.withdrawal_requested_at = participant.withdrawal_effective_at = participant.withdrawal_reason = None
    participant.status = "suspended" if await lifecycle.is_suspended(session, participant.id) else "active"
    return await saved(session, participant)


async def complete_withdrawal(session: AsyncSession, participant_id: UUID) -> None:
    participant = await lifecycle.load_participant(session, participant_id, for_update=True)
    if participant.status != "withdrawing" or participant.withdrawal_effective_at > now():
        await session.rollback()
        return
    await lifecycle.publish(session, await lifecycle.end_participation(session, participant, "withdrawn", WITHDRAWAL))
    await session.commit()
    logger.info(f"Participant {participant_id} has left the data space (3.6)")
