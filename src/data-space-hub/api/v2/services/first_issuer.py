"""The appointment of the first issuer (core 1.2, 9.2). Every other participant is checked by an appointed issuer and
receives its credential from one. As long as none has been appointed, the steering function records the checks itself."""
from api.v2 import db
from api.v2.clock import now
from api.v2.errors import conflict, invalid
from api.v2.identities import issuer_service
from api.v2.outbound import is_permitted_url
from api.v2.profile import accession_agreement
from api.v2.schemas import ApplicantData, Appointment, FirstIssuer, Session
from api.v2.services import applications, appointments, audit, delivery, issuing, lifecycle, roles
from api.v2.services.providers import Accounts, Mailer
from api.v2.wallets import Wallets
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def appoint(session: AsyncSession, caller: Session, body: FirstIssuer, accounts: Accounts, mailer: Mailer, wallets: Wallets) -> Appointment:
    # Two requests at once would otherwise both find that there is no issuer.
    await session.execute(text("LOCK TABLE ptf_appointment IN SHARE ROW EXCLUSIVE MODE"))
    if await roles.issuer_was_appointed(session):
        raise conflict("issuerAppointed", "An issuer has already been appointed. Further issuers apply for admission and are appointed as participants (1.3).")
    if issuing.MEMBERSHIP not in (body.scope.credential_types or []):
        raise invalid("The first issuer is appointed for the MembershipCredential, as no other issuer could admit participants (9.2).", code="scope")
    did = issuer_service().did
    await lifecycle.assert_did_free(session, did)
    app = await _admitted_application(session, caller, body)
    session.add(app)
    await session.flush()
    participant = applications.admitted(app, applications.evidenced_assurance(app.checks), app.activated_at, "active")
    # The hub signs as this DID with a key of its own, so its control needs no proof.
    participant.did = did
    if body.connector:
        participant.dsp_endpoint, participant.credential_service = body.connector.dsp_endpoint, body.connector.credential_service
    appointment = appointments.new_appointment(participant, body, "issuer")
    session.add(appointment)
    await session.flush()
    with issuing.refused_out_of_scope(issuing.MEMBERSHIP):
        credential = await issuing.issue_membership(session, participant, application_id=app.id)
    app.credential_id = credential.id
    audit.record(session, caller, "appointment.firstIssuer", appointment.id, f"{participant.legal_name}, {did}")
    account = await applications.create_account(app, accounts)
    await applications.link_account(session, app, participant, accounts)
    await session.commit()
    await delivery.deliver(session, credential.id, wallets)
    await applications.email_password(app, account.temporary_password, mailer)
    return appointments.to_api(appointment)


async def _admitted_application(session: AsyncSession, caller: Session, body: FirstIssuer) -> db.Application:
    """The record of the checks and of the decision, which every credential rests on (11.2)."""
    applicant = ApplicantData(**body.organisation.model_dump(), requested_roles=["participant", "issuer"], representative_declaration=True)
    applications.validate_applicant(applicant)
    if applicant.entity_type != "legalEntity":
        raise invalid("An issuer is a legal entity (9.2).", code="entityType")
    if body.agreement.version != accession_agreement().version:
        raise conflict("version", "A newer version of the agreement is in force.")
    if body.connector and not (is_permitted_url(body.connector.dsp_endpoint) and is_permitted_url(body.connector.credential_service)):
        raise invalid("Endpoints must be HTTPS URLs (13.2).")
    performed = {c.id: c for c in body.checks}
    if set(performed) != set(applications.ISSUER_CHECKS) or not all(c.evidence.strip() for c in performed.values()):
        raise invalid("State the evidence of the existence, authorisation and agreement checks (3.2).", code="checks")

    app = await applications.new_application(session, applicant)
    at = now()
    app.agreement_version, app.agreement_accepted_at, app.agreement_signed_by = body.agreement.version, body.agreement.signed_at, body.agreement.signed_by
    user = caller.user.id
    for check_id, stated in performed.items():
        check = applications.check_of(app, check_id)
        applications.assert_evidence_fits(check_id, stated.substantial_evidence)
        check.status, check.substantial_evidence = "passed", stated.substantial_evidence
        check.checked_at, check.checked_by, check.checked_by_user_id = stated.checked_at, "Steering function", user
        applications.add_evidence(app, check_id, stated.substantial_evidence or applications.BASIC_EVIDENCE[check_id], stated.evidence.strip(), user)
    control = applications.check_of(app, "didControl")
    control.status, control.checked_at, control.checked_by = "passed", at, "Data Space Hub"
    applications.add_evidence(app, "didControl", "didProof", "The hub holds the key of the DID and signs with it for the issuer service.")
    app.decision = db.Decision(outcome="approved", decided_at=at, decided_by="Steering function", decided_by_user_id=user)
    app.stage, app.email_confirmed_at, app.did_verified_at, app.activated_at = "active", at, at, at
    return app
