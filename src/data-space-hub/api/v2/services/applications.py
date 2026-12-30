"""Onboarding (3.3) from the application to the admission decision; api.v2.services.setup follows it.

The rules and messages follow the portal's mock (src/data-space-portal/src/mock/MockHub.ts), which
refuses the same requests with the same codes.
"""
import asyncio
import base64
import binascii
import hashlib
import re
import secrets
from datetime import datetime, timedelta
from typing import Iterable, Optional
from uuid import UUID, uuid4

from api.core.logging_config import setup_logging
from api.core.settings import PtfSettings
from api.v2 import db
from api.v2.clock import add_working_days, now
from api.v2.errors import ApiError, conflict, forbidden, invalid, not_found
from api.v2.ids import parse_id
from api.v2.paging import Paging, contains, fetch_page
from api.v2.profile import accession_agreement, profile, reference_prefix, required_assurance
from api.v2.schemas import (
    AdmissionCheck,
    AgreementAcceptance,
    AgreementInput,
    ApplicantData,
    Application,
    ApplicationReceipt,
    ApplicationSource,
    AssuranceLevel,
    CheckInput,
    Contact,
    Decision,
    EmailConfirmed,
    Evidence,
    LegalIdentifier,
    NewApplication,
    Page,
    RegistryLookupInput,
    RegistryLookupResult,
    RequestDecision,
    Session,
    SignedCopy,
)
from api.v2.services import emails, issuing, notices, roles
from api.v2.services.providers import AccountConflict, Accounts, ApplicantAccount, Mailer, MailError, RegistryProvider
from sqlalchemy import false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = setup_logging()

CHECK_IDS = ("existence", "authorisation", "agreement", "didControl")
ISSUER_CHECKS = ("existence", "authorisation", "agreement")
UNDECIDED = ("application", "verification", "decision")
COUNTRY = re.compile(r"^[A-Z]{2}$")
MAX_SIGNED_COPY = 10 * 1024 * 1024
# Each kind of evidence of substantial assurance belongs to one check (3.2).
SUBSTANTIAL_EVIDENCE = {"agreement": "qualifiedSignature", "authorisation": "registerAuthority"}
BASIC_EVIDENCE = {"existence": "registerEntry", "authorisation": "representativeDeclaration", "agreement": "signedAgreement"}
VERIFIED = {
    "qualifiedSignature": "The qualified electronic signature of the agreement was verified.",
    "registerAuthority": "The register lists the signatory as a representative of the organisation.",
}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ── Reading ───────────────────────────────────────────────────────


def to_api(app: db.Application) -> Application:
    community = app.community
    return Application(
        id=str(app.id),
        reference=app.reference,
        stage=app.stage,
        source=ApplicationSource(
            kind=app.source,
            community_id=str(community.id) if community else None,
            community_name=community.legal_name if community else None,
        ),
        applicant=ApplicantData(
            entity_type=app.entity_type,
            legal_name=app.legal_name,
            legal_identifier=LegalIdentifier(type=app.identifier_type, value=app.identifier_value, register_name=app.identifier_register),
            country=app.country,
            contact=Contact.model_validate(app.contact),
            requested_roles=app.requested_roles,
            public_administration=app.public_administration,
            website=app.website,
            representative_declaration=app.representative_declaration,
        ),
        required_assurance=app.required_assurance,
        submitted_at=app.submitted_at,
        email_confirmed_at=app.email_confirmed_at,
        agreement=(
            AgreementAcceptance(
                version=app.agreement_version,
                accepted_at=app.agreement_accepted_at,
                signed_by=app.agreement_signed_by,
                qualified_signature_file=app.agreement_signature_file,
                register_authority=app.agreement_register_authority,
            )
            if app.agreement_accepted_at
            else None
        ),
        checks=[
            AdmissionCheck(
                id=c.check_id,
                status=c.status,
                confirmed_by=c.confirmed_by,
                repeated_by_issuer=c.repeated_by_issuer,
                substantial_evidence=c.substantial_evidence,
                evidence=[Evidence(kind=e.kind, summary=e.summary, recorded_at=e.recorded_at) for e in c.evidence],
                note=c.note,
                checked_at=c.checked_at,
                checked_by=c.checked_by,
            )
            for c in app.checks
        ],
        decision_due_at=app.decision_due_at,
        decision=(
            Decision(outcome=app.decision.outcome, reason=app.decision.reason, decided_at=app.decision.decided_at, decided_by=app.decision.decided_by)
            if app.decision
            else None
        ),
        participant_id=str(app.participant.id) if app.participant else None,
        setup=app.setup,
        did_verified_at=app.did_verified_at,
        credential_id=str(app.credential_id) if app.credential_id else None,
        conformance=app.conformance,
        activated_at=app.activated_at,
    )


async def load(session: AsyncSession, application_id: str, *, for_update: bool = False) -> db.Application:
    pid = parse_id(application_id)
    statement = select(db.Application).where(db.Application.id == pid).execution_options(populate_existing=True)
    if for_update:
        statement = statement.with_for_update(of=db.Application)
    app = pid and (await session.scalars(statement)).unique().first()
    if not app:
        raise not_found("Application not found.")
    return app


def _visible_to(caller: Session):
    """The applications a caller may see: all for the issuer and the governing authority, otherwise its own."""
    if caller.has_role("governingAuthority", "issuer"):
        return None
    own = []
    if caller.application_id and parse_id(caller.application_id):
        own.append(db.Application.id == parse_id(caller.application_id))
    if caller.has_role("participant") and caller.participant_id and parse_id(caller.participant_id):
        participants_application = select(db.Participant.application_id).where(db.Participant.id == parse_id(caller.participant_id))
        own.append(db.Application.id == participants_application.scalar_subquery())
    if caller.has_role("community") and caller.community_id and parse_id(caller.community_id):
        own.append((db.Application.source == "community") & (db.Application.community_id == parse_id(caller.community_id)))
    return or_(*own) if own else false()


def _can_see(caller: Session, app: db.Application) -> bool:
    if caller.has_role("governingAuthority", "issuer"):
        return True
    if caller.application_id == str(app.id):
        return True
    if caller.has_role("participant") and caller.participant_id and app.participant and str(app.participant.id) == caller.participant_id:
        return True
    return caller.has_role("community") and app.source == "community" and str(app.community_id) == caller.community_id


async def list_applications(
    session: AsyncSession,
    caller: Session,
    page: Paging,
    stages: Optional[list[str]],
    source: Optional[str],
    community_id: Optional[str],
    q: Optional[str],
) -> Page[Application]:
    statement = select(db.Application)
    visible = _visible_to(caller)
    if visible is not None:
        statement = statement.where(visible)
    if stages:
        statement = statement.where(db.Application.stage.in_(stages))
    if source:
        statement = statement.where(db.Application.source == source)
    if community_id:
        statement = statement.where(db.Application.source == "community", db.Application.community_id == parse_id(community_id))
    if q:
        statement = statement.where(
            or_(contains(db.Application.legal_name, q), contains(db.Application.reference, q), contains(db.Application.identifier_value, q))
        )
    rows, total = await fetch_page(session, statement.order_by(db.Application.submitted_at.desc(), db.Application.id), page)
    return Page[Application](items=[to_api(a) for a in rows], total=total)


async def get_application(session: AsyncSession, caller: Session, application_id: str) -> Application:
    app = await load(session, application_id)
    if not _can_see(caller, app):
        raise forbidden("You may not see this application.")
    return to_api(app)


# ── Changing ──────────────────────────────────────────────────────


def check_of(app: db.Application, check_id: str) -> db.AdmissionCheck:
    return next(c for c in app.checks if c.check_id == check_id)


def add_evidence(app: db.Application, check_id: str, kind: str, summary: str, user_id: Optional[str] = None) -> None:
    check_of(app, check_id).evidence.append(
        db.Evidence(application_id=app.id, check_id=check_id, kind=kind, summary=summary, recorded_at=now(), recorded_by_user_id=user_id)
    )


def _complete_if_ready(app: db.Application) -> None:
    """Complete once the email is confirmed and the agreement accepted; the decision deadline starts (3.3)."""
    if app.stage == "application" and app.email_confirmed_at and app.agreement_accepted_at:
        app.stage = "verification"
        app.decision_due_at = add_working_days(now(), profile().timing.admission_decision.value)


async def saved(session: AsyncSession, app: db.Application) -> Application:
    application_id = str(app.id)
    await session.commit()
    return to_api(await load(session, application_id))


def assert_country(country: str) -> None:
    if not COUNTRY.match(country):
        raise invalid("The country must be an ISO 3166-1 alpha-2 code.")


def assert_accepted_identifier(entity_type: str, identifier_type: str) -> None:
    accepted = profile().accepted_identifiers
    options = accepted.natural_person if entity_type == "naturalPerson" else accepted.legal_entity
    if not any(option.type == identifier_type for option in options):
        raise invalid("This identifier type is not accepted (9.1, P7).", code="identifier")


def validate_applicant(applicant: ApplicantData, *, through_community: bool = False) -> None:
    p = profile()
    if (
        not applicant.legal_name.strip()
        or not applicant.legal_identifier.value.strip()
        or not applicant.contact.name.strip()
        or "@" not in applicant.contact.email
    ):
        raise invalid("Name, legal identifier, contact person and email are required.")
    assert_country(applicant.country)
    if not applicant.representative_declaration:
        raise invalid("The declaration of authority is required (3.2).")
    if applicant.entity_type == "naturalPerson":
        if not p.natural_persons.admitted:
            raise invalid("This data space does not admit natural persons (3.1).", code="notEligible")
        if p.natural_persons.only_through_community and not through_community:
            raise invalid("Natural persons are admitted only through a community (3.4, P25).", code="throughCommunity")
    assert_accepted_identifier(applicant.entity_type, applicant.legal_identifier.type)


async def new_application(session: AsyncSession, applicant: ApplicantData, *, community_id: Optional[UUID] = None) -> db.Application:
    """With its four checks pending, not yet added to the session."""
    roles = applicant.requested_roles if "participant" in applicant.requested_roles else ["participant", *applicant.requested_roles]
    number = await session.scalar(select(db.APPLICATION_NUMBER.next_value()))
    return db.Application(
        id=uuid4(),
        number=number,
        reference=f"{reference_prefix(profile())}-APP-{number:04d}",
        stage="application",
        source="community" if community_id else "portal",
        community_id=community_id,
        entity_type=applicant.entity_type,
        legal_name=applicant.legal_name.strip(),
        identifier_type=applicant.legal_identifier.type,
        identifier_value=applicant.legal_identifier.value.strip(),
        identifier_register=applicant.legal_identifier.register_name,
        country=applicant.country,
        contact=applicant.contact.model_dump(exclude_none=True),
        requested_roles=roles,
        public_administration=applicant.public_administration,
        website=applicant.website,
        representative_declaration=True,
        required_assurance=required_assurance(profile(), applicant.entity_type, applicant.public_administration, roles),
        submitted_at=now(),
        checks=[db.AdmissionCheck(check_id=check_id, position=i, status="pending", evidence=[]) for i, check_id in enumerate(CHECK_IDS)],
    )


async def submit(session: AsyncSession, body: NewApplication, mailer: Mailer) -> ApplicationReceipt:
    applicant = body.applicant
    validate_applicant(applicant)
    app = await new_application(session, applicant)
    reference = app.reference
    add_evidence(app, "authorisation", "representativeDeclaration", f"{applicant.contact.name} declared to be an authorised representative.")
    token = secrets.token_urlsafe(32)
    session.add(app)
    session.add(
        db.EmailConfirmation(token_hash=_hash(token), application_id=app.id, expires_at=now() + timedelta(hours=PtfSettings.email_confirmation_hours))
    )
    await session.flush()
    subject, html_body = emails.confirmation(applicant.contact.name, reference, token)
    try:
        await asyncio.to_thread(mailer.send, applicant.contact.email, subject, html_body)
    except MailError as e:
        logger.error(f"Confirmation email for {reference} not sent: {e}")
        await session.rollback()
        raise ApiError(503, "mailUnavailable", "The confirmation email could not be sent. Try again later.")
    await session.commit()
    return ApplicationReceipt(id=str(app.id), reference=reference, email=applicant.contact.email)


async def create_account(app: db.Application, accounts: Accounts) -> ApplicantAccount:
    try:
        account = await asyncio.to_thread(accounts.ensure_applicant, app.contact["email"], app.contact["name"], str(app.id))
    except AccountConflict:
        raise conflict(
            "accountExists", "This email address already belongs to the account of another application. Apply with another contact email address."
        )
    except Exception as e:
        logger.error(f"No account for application {app.reference}: {e}")
        raise ApiError(503, "accountsUnavailable", "The account could not be created. Try again later.")
    app.account_user_id = account.user_id
    return account


async def confirm_email(session: AsyncSession, token: str, accounts: Accounts, mailer: Mailer) -> EmailConfirmed:
    confirmation = await session.get(db.EmailConfirmation, _hash(token))
    if not confirmation or confirmation.expires_at <= now():
        raise not_found("The confirmation link is invalid or has expired.", code="invalidToken")
    app = await load(session, str(confirmation.application_id), for_update=True)
    if app.email_confirmed_at:
        return EmailConfirmed(reference=app.reference)

    email = app.contact["email"]
    account = await create_account(app, accounts)
    app.email_confirmed_at = now()
    add_evidence(app, "authorisation", "emailDomain", f"Control of {email} confirmed.")
    _complete_if_ready(app)
    await session.commit()

    await email_password(app, account.temporary_password, mailer)
    return EmailConfirmed(reference=app.reference)


async def email_password(app: db.Application, temporary_password: Optional[str], mailer: Mailer) -> None:
    if not temporary_password:
        return
    email = app.contact["email"]
    subject, html_body = emails.applicant_account(app.contact["name"], app.reference, email, temporary_password, active=app.stage == "active")
    try:
        await asyncio.to_thread(mailer.send, email, subject, html_body)
    except MailError as e:
        logger.error(f"Account email for {app.reference} not sent: {e}")


def _signed_pdf(copy: SignedCopy) -> bytes:
    try:
        content = base64.b64decode(copy.content, validate=True)
    except (binascii.Error, ValueError):
        raise invalid("The signed copy could not be read. Upload it again.", code="signedCopy")
    if not content.startswith(b"%PDF-"):
        raise invalid("Upload the signed agreement as a PDF file.", code="signedCopy")
    if len(content) > MAX_SIGNED_COPY:
        raise invalid("The signed copy is larger than 10 MB.", code="signedCopy")
    return content


async def _store_signed_copy(session: AsyncSession, app: db.Application, copy: Optional[SignedCopy], user_id: str) -> Optional[str]:
    """Replaces what was uploaded with an earlier acceptance. Returns the SHA-256 of the new copy."""
    content = _signed_pdf(copy) if copy else None
    earlier = await session.get(db.AgreementDocument, app.id)
    if earlier:
        await session.delete(earlier)
        await session.flush()
    if content is None:
        return None
    digest = hashlib.sha256(content).hexdigest()
    session.add(
        db.AgreementDocument(
            application_id=app.id, file_name=copy.file_name, content=content, sha256=digest, uploaded_at=now(), uploaded_by_user_id=user_id
        )
    )
    return digest


def _verify_again(app: db.Application, *check_ids: str) -> None:
    for check in (check_of(app, i) for i in check_ids):
        check.status = "pending"
        check.substantial_evidence = check.checked_at = check.checked_by = check.checked_by_user_id = check.note = None


async def accept_agreement(session: AsyncSession, caller: Session, application_id: str, body: AgreementInput) -> Application:
    app = await load(session, application_id, for_update=True)
    if caller.application_id != str(app.id):
        raise forbidden("Only the applicant may do this.")
    if app.stage not in ("application", "verification"):
        raise conflict("stage", "The agreement can no longer be changed.")
    if not app.email_confirmed_at:
        raise conflict("emailUnconfirmed", "Confirm your email address first.")
    if body.version != accession_agreement().version:
        raise conflict("version", "A newer version of the agreement is in force.")
    if not body.signed_by.strip():
        raise invalid("State who signs the agreement.")
    if app.required_assurance == "substantial" and not body.signed_copy and not body.register_authority:
        raise invalid(
            "Substantial assurance requires a qualified electronic signature or the representative's authority in the register (3.2).",
            code="assurance",
        )

    user = caller.user.id
    digest = await _store_signed_copy(session, app, body.signed_copy, user)
    # What the issuer has verified concerned the earlier acceptance.
    _verify_again(app, "agreement", *(("authorisation",) if body.signed_by != app.agreement_signed_by else ()))
    app.agreement_version = body.version
    app.agreement_accepted_at = now()
    app.agreement_signed_by = body.signed_by
    app.agreement_signature_file = body.signed_copy.file_name if body.signed_copy else None
    app.agreement_register_authority = body.register_authority
    add_evidence(app, "agreement", "signedAgreement", f"Accession agreement {body.version} accepted by {body.signed_by}.", user)
    if body.signed_copy:
        add_evidence(app, "agreement", "qualifiedSignature", f"Signed copy uploaded: {body.signed_copy.file_name} (SHA-256 {digest}).", user)
    if body.register_authority:
        listed = f"{body.signed_by} is stated to be listed as a representative in the register."
        add_evidence(app, "authorisation", "registerAuthority", listed, user)
    _complete_if_ready(app)
    return await saved(session, app)


async def signed_copy(session: AsyncSession, caller: Session, application_id: str) -> db.AgreementDocument:
    app = await load(session, application_id)
    if not _can_see(caller, app):
        raise forbidden("You may not see this application.")
    document = await session.get(db.AgreementDocument, app.id)
    if not document:
        raise not_found("No signed copy of the agreement was uploaded.")
    return document


async def _issuer_name(session: AsyncSession, caller: Session) -> str:
    """The organisation whose issuer service the caller operates."""
    own = parse_id(caller.issuer_id or "")
    appointment = own and (await session.scalars(roles.in_effect("issuer", own))).unique().first()
    if not appointment:
        raise conflict("noIssuer", "Your organisation is not appointed as an issuer.")
    return f"{appointment.participant.legal_name} issuer service"


def evidenced_assurance(checks: Iterable) -> AssuranceLevel:
    """The level that the passed checks support, whatever the applicant's roles require (3.2)."""
    return "substantial" if any(c.status == "passed" and c.substantial_evidence for c in checks) else "basic"


def assert_evidence_fits(check_id: str, evidence: Optional[str]) -> None:
    if evidence and SUBSTANTIAL_EVIDENCE.get(check_id) != evidence:
        raise invalid("This check does not provide the stated evidence of substantial assurance (3.2).", code="substantialEvidence")


async def _assert_substantial_evidence(session: AsyncSession, app: db.Application, check_id: str, body: CheckInput) -> None:
    if not body.substantial_evidence:
        return
    assert_evidence_fits(check_id, body.substantial_evidence)
    if body.status != "passed":
        raise invalid("Only a passed check provides evidence of substantial assurance (3.2).", code="substantialEvidence")
    if app.source == "portal" and body.substantial_evidence == "qualifiedSignature" and not await session.get(db.AgreementDocument, app.id):
        raise conflict("noSignedCopy", "The applicant has not uploaded a signed copy of the agreement, so there is no signature to verify (3.2).")


async def record_check(session: AsyncSession, caller: Session, application_id: str, check_id: str, body: CheckInput) -> Application:
    app = await load(session, application_id, for_update=True)
    if check_id == "didControl":
        raise invalid("DID control is proven by the applicant in the set-up step (3.3).")
    if app.stage not in ("verification", "decision"):
        raise conflict("stage", "Checks are recorded during verification.")
    if body.status == "failed" and not (body.note or "").strip():
        raise invalid("State why the check failed.")
    await issuing.assert_covered(session, caller, app.community_id)
    await _assert_substantial_evidence(session, app, check_id, body)

    check = check_of(app, check_id)
    check.status = body.status
    check.note = body.note
    check.checked_at = now()
    check.checked_by = await _issuer_name(session, caller)
    check.checked_by_user_id = caller.user.id
    if app.source == "portal" or check.repeated_by_issuer:
        check.confirmed_by = "issuer"
    for item in body.evidence:
        add_evidence(app, check_id, item.kind, item.summary, caller.user.id)
    if body.substantial_evidence or check.confirmed_by == "issuer" or body.status == "failed":
        check.substantial_evidence = body.substantial_evidence
    if body.substantial_evidence:
        add_evidence(app, check_id, body.substantial_evidence, VERIFIED[body.substantial_evidence], caller.user.id)
    if app.stage == "verification" and all(check_of(app, c).status != "pending" for c in ISSUER_CHECKS):
        app.stage = "decision"
    return await saved(session, app)


def record_consultation(session: AsyncSession, caller: Session, identifier: LegalIdentifier, country: str, name: str) -> None:
    """What the issuer found when it consulted the register itself."""
    found = RegistryLookupResult(
        identifier=identifier,
        country=country,
        register_name=identifier.register_name or "Consulted by the issuer",
        found=True,
        registered_name=name,
        checked_at=now(),
    )
    _record_lookup(session, caller, "issuer", found)


def _record_lookup(session: AsyncSession, caller: Session, provider: str, result: RegistryLookupResult) -> None:
    session.add(
        db.RegistryLookup(
            provider=provider,
            identifier_type=result.identifier.type,
            identifier_value=result.identifier.value,
            country=result.country[:2],
            found=result.found,
            result=result.model_dump(mode="json", by_alias=True),
            checked_at=result.checked_at,
            checked_by_user_id=caller.user.id,
        )
    )


async def lookup_registry(session: AsyncSession, caller: Session, body: RegistryLookupInput, registry: RegistryProvider) -> RegistryLookupResult:
    result = await asyncio.to_thread(registry.lookup, body.identifier, body.country)
    _record_lookup(session, caller, registry.name, result)
    await session.commit()
    return result


async def decide(
    session: AsyncSession, caller: Session, application_id: str, body: RequestDecision, accounts: Accounts, mailer: Mailer
) -> Application:
    app = await load(session, application_id, for_update=True)
    if app.stage not in UNDECIDED:
        raise conflict("stage", "This application has already been decided.")
    decided_at = now()
    decision = db.Decision(
        application_id=app.id,
        outcome=body.outcome,
        reason=body.reason,
        decided_at=decided_at,
        decided_by="Admission function",
        decided_by_user_id=caller.user.id,
    )

    if body.outcome == "rejected":
        if not (body.reason or "").strip():
            raise invalid("A rejection states its reason (3.3).", code="reasonRequired")
        app.decision = decision
        app.stage = "rejected"
        rejected = await saved(session, app)
        await notices.admission_decided(mailer, app)
        return rejected

    failing = [c for c in ISSUER_CHECKS if check_of(app, c).status != "passed"]
    if failing:
        raise conflict("checksIncomplete", f"The issuer has not passed these checks yet: {', '.join(failing)}.")
    assurance = evidenced_assurance(app.checks)
    if app.required_assurance == "substantial" and assurance != "substantial":
        raise conflict(
            "assuranceEvidence",
            "The applicant's roles require substantial assurance. The issuer has not confirmed yet that it verified a qualified signature "
            "or the signatory's authority in the register (3.2, P6).",
        )
    app.decision = decision
    participant = admitted(app, assurance, decided_at, "onboarding")
    session.add(participant)
    app.stage = "setup"
    await session.flush()
    await link_account(session, app, participant, accounts)
    decided = await saved(session, app)
    await notices.admission_decided(mailer, app)
    return decided


def admitted(app: db.Application, assurance: AssuranceLevel, at: datetime, status: str) -> db.Participant:
    return db.Participant(
        entity_type=app.entity_type,
        legal_name=app.legal_name,
        identifier_type=app.identifier_type,
        identifier_value=app.identifier_value,
        identifier_register=app.identifier_register,
        country=app.country,
        contact=app.contact,
        assurance_level=assurance,
        public_administration=app.public_administration,
        status=status,
        member_of_id=app.community_id,
        application_id=app.id,
        admitted_at=at,
    )


async def link_account(session: AsyncSession, app: db.Application, participant: db.Participant, accounts: Accounts) -> None:
    if not app.account_user_id:
        return
    try:
        await asyncio.to_thread(accounts.link_participant, app.account_user_id, str(participant.id))
    except Exception as e:
        logger.error(f"Participant {participant.id} not linked to the account of {app.reference}: {e}")
        await session.rollback()
        raise ApiError(503, "accountsUnavailable", "The applicant's account could not be updated. Try again later.")
