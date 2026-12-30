"""Set-up, issuance and testing (3.3 steps 4 to 6), from the admission decision to the active participant."""
import asyncio
from typing import Literal, Optional
from uuid import UUID

from api.core.logging_config import setup_logging
from api.v2 import db
from api.v2 import did as dids
from api.v2.clock import now
from api.v2.credentials.dates import iso
from api.v2.errors import ApiError, conflict, forbidden, invalid
from api.v2.ids import parse_id
from api.v2.outbound import is_permitted_url
from api.v2.profile import profile
from api.v2.schemas import Application, DidChallenge, HostedSetup, HostedSetupInput, OwnSetup, Session, SetupInput
from api.v2.services import applications, delivery, did_proof, emails, issuing, lifecycle, roles
from api.v2.services.conformance import ConformanceTester, subject_of, tested
from api.v2.services.hosting import HostedConnector, Hosting, HostingUnavailable
from api.v2.services.providers import Mailer, MailError
from api.v2.wallets import Wallets
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

logger = setup_logging()


async def _own(session: AsyncSession, caller: Session, application_id: str, *, for_update: bool = True) -> db.Application:
    """A member registered through a community has no portal account: its community acts for it (3.4)."""
    app = await applications.load(session, application_id, for_update=for_update)
    through_community = app.source == "community" and caller.has_role("community") and str(app.community_id) == caller.community_id
    if not through_community and caller.application_id != str(app.id):
        raise forbidden("Only the applicant may do this.")
    return app


# ── Set-up ────────────────────────────────────────────────────────


async def save_setup(
    session: AsyncSession, caller: Session, application_id: str, body: SetupInput, hosting: Hosting, mailer: Mailer, wallets: Wallets
) -> Application:
    app = await _own(session, caller, application_id)
    if app.stage != "setup":
        raise conflict("stage", "Set-up follows the admission decision (3.3 step 4).")
    if isinstance(body, HostedSetupInput):
        return await _set_up_hosted(session, app, body, hosting, mailer, wallets)
    await validate_own(session, body, app.participant.id)
    app.setup = body.model_dump(mode="json", by_alias=True)
    await _drop_challenge(session, app)
    return await applications.saved(session, app)


async def validate_own(session: AsyncSession, body: OwnSetup, participant_id: Optional[UUID] = None) -> None:
    permitted = profile().did_methods
    if dids.method(body.did) not in permitted:
        raise invalid(f"The DID must use a permitted method: {', '.join(f'did:{m}' for m in permitted)} (9.1, P24).", code="didMethod")
    if not dids.is_well_formed(body.did):
        raise invalid(f"{body.did} is not a valid DID (9.1).")
    if not is_permitted_url(body.dsp_endpoint) or not is_permitted_url(body.credential_service):
        raise invalid("Endpoints must be HTTPS URLs (13.2).")
    await lifecycle.assert_did_free(session, body.did, participant_id)


async def engage_hosting(session: AsyncSession, hosting_provider_id: str) -> HostedSetup:
    """The set-up as it is requested from an appointed hosting provider, accepted now."""
    provider = parse_id(hosting_provider_id)
    appointment = provider and (await session.scalars(roles.in_effect("hostingProvider", provider))).unique().first()
    if not appointment:
        raise invalid("Choose an appointed hosting provider (9.5).", code="hostingProvider")
    return HostedSetup(
        mode="hosted",
        hosting_provider_id=str(appointment.participant_id),
        hosting_provider_name=appointment.participant.legal_name,
        hosting_agreement_accepted_at=now(),
        provisioning="requested",
    )


async def _set_up_hosted(
    session: AsyncSession, app: db.Application, body: HostedSetupInput, hosting: Hosting, mailer: Mailer, wallets: Wallets
) -> Application:
    requested = await engage_hosting(session, body.hosting_provider_id)
    if not body.accept_hosting_agreement:
        raise invalid("The hosting agreement must be accepted (8.1).", code="hostingAgreement")
    application_id = app.id
    await _provision(session, app, requested, hosting, mailer)
    return await _issued(session, application_id, wallets)


async def _provision(session: AsyncSession, app: db.Application, requested: HostedSetup, hosting: Hosting, mailer: Mailer) -> None:
    await lifecycle.assert_did_free(session, hosting.did_of(app.legal_name, app.number), app.participant.id)
    try:
        connector = await hosting.provision(app.legal_name, app.number)
    except HostingUnavailable as e:
        logger.error(f"No hosted connector for {app.reference}: {e}")
        await session.rollback()
        raise ApiError(503, "hostingUnavailable", "The hosted connector could not be created. Try again later.")
    try:
        ready = requested.model_copy(update={"provisioning": "ready", "did": connector.did})
        app.setup = ready.model_dump(mode="json", by_alias=True)
        app.participant.hosting_provider_id = parse_id(requested.hosting_provider_id)
        app.participant.dsp_endpoint = connector.dsp_endpoint
        app.participant.credential_service = connector.credential_service
        await _drop_challenge(session, app)
        await _record_control(session, app, connector.did, "DID created by the hosting provider on the applicant's instruction (9.5).")
    except Exception:
        await session.rollback()
        await hosting.remove(connector)
        raise
    await _email_account(app.contact, connector, mailer)


async def _email_account(contact: dict, connector: HostedConnector, mailer: Mailer) -> None:
    subject, html_body = emails.hosted_connector(contact["name"], connector.dashboard_url, connector.username, connector.temporary_password)
    try:
        await asyncio.to_thread(mailer.send, contact["email"], subject, html_body)
    except MailError as e:
        logger.error(f"Account email for the hosted connector {connector.username} not sent: {e}")


# ── Proof of DID control ──────────────────────────────────────────


async def _drop_challenge(session: AsyncSession, app: db.Application) -> None:
    challenge = await session.get(db.DidChallenge, app.id)
    if challenge:
        await session.delete(challenge)


def _own_setup(app: db.Application) -> Optional[OwnSetup]:
    return OwnSetup.model_validate(app.setup) if app.stage == "setup" and (app.setup or {}).get("mode") == "own" else None


async def create_challenge(session: AsyncSession, caller: Session, application_id: str) -> DidChallenge:
    app = await _own(session, caller, application_id)
    setup = _own_setup(app)
    if not setup:
        raise conflict("stage", "Register your own DID first.")
    await _drop_challenge(session, app)
    await session.flush()
    challenge = db.DidChallenge(application_id=app.id, **did_proof.new_challenge(setup.did))
    session.add(challenge)
    await session.commit()
    return did_proof.to_api(challenge)


async def submit_proof(
    session: AsyncSession, caller: Session, application_id: str, compact: str, resolver: dids.DidResolver, wallets: Wallets
) -> Application:
    app = await _own(session, caller, application_id)
    challenge = await session.get(db.DidChallenge, app.id)
    did_proof.assert_current(challenge)
    setup = _own_setup(app)
    if not setup:
        raise conflict("stage", "Register your own DID first.")
    await did_proof.verify(compact, challenge, resolver)
    await lifecycle.assert_did_free(session, setup.did, app.participant.id)
    _register_endpoints(app, setup)
    await session.delete(challenge)
    await _record_control(session, app, setup.did, f"Challenge signed with a key from the DID document of {setup.did}.")
    return await _issued(session, app.id, wallets)


def _register_endpoints(app: db.Application, setup: OwnSetup) -> None:
    app.participant.dsp_endpoint = setup.dsp_endpoint
    app.participant.credential_service = setup.credential_service


async def _record_control(
    session: AsyncSession, app: db.Application, did: str, summary: str, *, confirmed_by: Literal["issuer", "community"] = "issuer"
) -> None:
    app.participant.did = did
    check = applications.check_of(app, "didControl")
    check.status = "passed"
    check.confirmed_by = confirmed_by
    check.checked_at = now()
    applications.add_evidence(app, "didControl", "didProof" if confirmed_by == "issuer" else "communityConfirmation", summary)
    app.did_verified_at = now()
    app.stage = "issuance"
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise conflict("didTaken", "This DID already belongs to another participant (9.1).")


# ── Members registered through a community (3.4) ──────────────────


async def set_up_member(session: AsyncSession, application_id: UUID, hosting: Hosting, mailer: Mailer, wallets: Wallets) -> None:
    """The community stated the set-up with the registration, so it follows the admission at once. If the
    hosted connector is unavailable, api.v2.services.maintenance repeats the attempt."""
    app = await applications.load(session, str(application_id), for_update=True)
    if app.source != "community" or app.stage != "setup" or not app.setup:
        await session.rollback()
        return
    try:
        if app.setup["mode"] == "hosted":
            await _provision(session, app, HostedSetup.model_validate(app.setup), hosting, mailer)
        elif applications.check_of(app, "didControl").repeated_by_issuer:
            # The member signs a challenge, which its community requests for it.
            await session.rollback()
            return
        else:
            own = OwnSetup.model_validate(app.setup)
            await lifecycle.assert_did_free(session, own.did, app.participant.id)
            _register_endpoints(app, own)
            summary = f"Control of {own.did} confirmed by {app.community.legal_name}."
            await _record_control(session, app, own.did, summary, confirmed_by="community")
    except ApiError as e:
        await session.rollback()
        logger.error(f"Set-up of application {application_id} not completed yet: {e.message}")
        return
    await issue_and_deliver(session, application_id, wallets)


# ── Issuance ──────────────────────────────────────────────────────


async def _issued(session: AsyncSession, application_id: UUID, wallets: Wallets) -> Application:
    """The application after a first attempt. If that failed, it stays in the stage `issuance` and
    api.v2.services.maintenance repeats it."""
    await issue_and_deliver(session, application_id, wallets)
    return applications.to_api(await applications.load(session, str(application_id)))


async def issue_and_deliver(session: AsyncSession, application_id: UUID, wallets: Wallets) -> None:
    """Issues without a manual step once the admission is recorded and the DID proven (10.4)."""
    try:
        credential_id = await _issue(session, application_id)
    except Exception as e:
        await session.rollback()
        logger.error(f"No MembershipCredential for application {application_id} yet: {e}")
        return
    if credential_id:
        await delivery.deliver(session, credential_id, wallets)


async def _issue(session: AsyncSession, application_id: UUID) -> Optional[UUID]:
    app = await applications.load(session, str(application_id), for_update=True)
    # The issuer service cannot issue without a recorded admission decision (11.2).
    if app.stage != "issuance" or not app.decision or app.decision.outcome != "approved":
        await session.rollback()
        return None
    credential = await issuing.issue_membership(session, app.participant, application_id=app.id)
    app.credential_id = credential.id
    app.stage = "testing"
    await session.commit()
    logger.info(f"Issued {credential.type} {credential.id} to {credential.holder_did}, valid until {iso(credential.valid_until)}")
    return credential.id


# ── Conformance test ──────────────────────────────────────────────


async def run_conformance_test(session: AsyncSession, caller: Session, application_id: str, tester: ConformanceTester) -> Application:
    app = await _own(session, caller, application_id, for_update=False)
    if app.stage != "testing":
        raise conflict("stage", "The test follows issuance (3.3 step 6).")
    result = await tested(session, tester, subject_of(app.participant))

    app = await applications.load(session, application_id, for_update=True)
    if app.stage != "testing":
        raise conflict("stage", "The test follows issuance (3.3 step 6).")
    app.conformance = app.participant.last_conformance = result.model_dump(mode="json", by_alias=True)
    if result.passed:
        app.stage = "active"
        app.activated_at = result.ran_at
        app.participant.status = "active"
        app.participant.listed_since = result.ran_at
    return await applications.saved(session, app)
