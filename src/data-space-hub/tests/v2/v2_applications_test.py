"""Onboarding (3.3) from the application to the admission decision."""
import base64
import re
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
import pytest_asyncio
from api.v2 import db as tables
from api.v2.app import app as api_v2
from api.v2.services import applications as service
from api.v2.services.providers import AccountConflict, ApplicantAccount, MailError, get_accounts, get_mailer
from sqlalchemy import func, select, update

from . import seed
from .conftest import ADMISSION, ISSUER, ISSUER_ID, STEERING, user


class FakeAccounts:
    def __init__(self):
        self.users: dict[str, tuple[str, str]] = {}
        self.participants: dict[str, str] = {}

    def ensure_applicant(self, email: str, name: str, application_id: str) -> ApplicantAccount:
        if email in self.users:
            user_id, linked = self.users[email]
            if linked != application_id:
                raise AccountConflict(email)
            return ApplicantAccount(user_id=user_id, temporary_password=None)
        user_id = f"kc-{len(self.users) + 1}"
        self.users[email] = (user_id, application_id)
        return ApplicantAccount(user_id=user_id, temporary_password="Temporary-1")

    def link_participant(self, user_id: str, participant_id: str) -> None:
        self.participants[user_id] = participant_id


class FakeMailer:
    def __init__(self):
        self.sent: list[tuple[str, str, str]] = []
        self.down = False

    def send(self, recipient: str, subject: str, html_body: str) -> None:
        if self.down:
            raise MailError("connection refused")
        self.sent.append((recipient, subject, html_body))

    def token(self, reference: str) -> str:
        body = next(b for r, s, b in self.sent if s == f"Confirm your email address for application {reference}")
        return re.search(r"token=([\w-]+)", body).group(1)


class Onboarding:
    def __init__(self, hub, accounts: FakeAccounts, mailer: FakeMailer):
        self.hub = hub
        self.accounts = accounts
        self.mailer = mailer

    async def apply(self, name: str = "Green Fields Sp. z o.o.", email: str = "anna@greenfields.example", **applicant) -> dict:
        body = {
            "entityType": "legalEntity",
            "legalName": name,
            "legalIdentifier": {"type": "vat", "value": "PL5260250274"},
            "country": "PL",
            "contact": {"name": "Anna Nowak", "email": email},
            "requestedRoles": ["participant"],
            "publicAdministration": False,
            "representativeDeclaration": True,
            **applicant,
        }
        response = await self.hub.sign_in(None).post("/applications", {"applicant": body})
        assert response.status_code == 201, response.text
        return response.json()

    async def confirm(self, receipt: dict):
        return await self.hub.sign_in(None).post("/applications/email-confirmations", {"token": self.mailer.token(receipt["reference"])})

    def applicant(self, receipt: dict):
        return user("applicant", application_id=receipt["id"])

    async def accept(self, receipt: dict, **body):
        agreement = {"version": "0.2-draft", "signedBy": "Anna Nowak", **body}
        return await self.hub.sign_in(self.applicant(receipt)).post(f"/applications/{receipt['id']}/agreement", agreement)

    async def complete(self, **applicant) -> dict:
        receipt = await self.apply(**applicant)
        assert (await self.confirm(receipt)).status_code == 200
        assert (await self.accept(receipt)).status_code == 200
        return receipt

    async def check(self, receipt: dict, check_id: str, status: str = "passed", **body):
        return await self.hub.sign_in(ISSUER).put(f"/applications/{receipt['id']}/checks/{check_id}", {"status": status, **body})

    async def application(self, receipt: dict) -> dict:
        return (await self.hub.sign_in(ADMISSION).get(f"/applications/{receipt['id']}")).json()


@pytest_asyncio.fixture
async def onboarding(hub):
    accounts, mailer = FakeAccounts(), FakeMailer()
    api_v2.dependency_overrides[get_accounts] = lambda: accounts
    api_v2.dependency_overrides[get_mailer] = lambda: mailer
    return Onboarding(hub, accounts, mailer)


@pytest_asyncio.fixture
async def issuer(db):
    pcss = await seed.participant(db, "PCSS", id=ISSUER_ID)
    await seed.appointment(db, pcss, "issuer")
    return pcss


# ── Application and email confirmation ────────────────────────────


@pytest.mark.asyncio
async def test_an_application_is_received_and_a_confirmation_link_is_emailed(onboarding):
    receipt = await onboarding.apply(requestedRoles=["hostingProvider"])

    assert re.fullmatch(r"CEADS-APP-\d{4}", receipt["reference"])
    assert receipt["email"] == "anna@greenfields.example"
    [(recipient, subject, body)] = onboarding.mailer.sent
    assert recipient == "anna@greenfields.example"
    assert receipt["reference"] in subject
    assert "/apply/confirm?token=" in body

    app = await onboarding.application(receipt)
    assert app["stage"] == "application"
    assert app["source"] == {"kind": "portal"}
    assert app["applicant"]["requestedRoles"] == ["participant", "hostingProvider"]
    assert app["requiredAssurance"] == "substantial"
    assert [(c["id"], c["status"], c["confirmedBy"]) for c in app["checks"]] == [
        ("existence", "pending", None),
        ("authorisation", "pending", None),
        ("agreement", "pending", None),
        ("didControl", "pending", None),
    ]
    assert [e["kind"] for e in app["checks"][1]["evidence"]] == ["representativeDeclaration"]
    assert "emailConfirmedAt" not in app and "decisionDueAt" not in app and "participantId" not in app


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change, code, message",
    [
        ({"contact": {"name": "Anna Nowak", "email": "no-at-sign"}}, "invalid", "Name, legal identifier, contact person and email are required."),
        ({"legalName": "  "}, "invalid", "Name, legal identifier, contact person and email are required."),
        ({"country": "pl"}, "invalid", "The country must be an ISO 3166-1 alpha-2 code."),
        ({"representativeDeclaration": False}, "invalid", "The declaration of authority is required (3.2)."),
        (
            {"entityType": "naturalPerson", "legalIdentifier": {"type": "nationalRegister", "value": "123"}},
            "throughCommunity",
            "Natural persons are admitted only through a community (3.4, P25).",
        ),
    ],
)
async def test_an_application_that_breaks_the_profile_is_refused(onboarding, change, code, message):
    body = {
        "entityType": "legalEntity",
        "legalName": "Green Fields",
        "legalIdentifier": {"type": "vat", "value": "PL5260250274"},
        "country": "PL",
        "contact": {"name": "Anna Nowak", "email": "anna@greenfields.example"},
        "requestedRoles": [],
        "publicAdministration": False,
        "representativeDeclaration": True,
        **change,
    }

    response = await onboarding.hub.post("/applications", {"applicant": body})

    assert response.status_code == 422
    assert response.json() == {"code": code, "message": message}
    assert onboarding.mailer.sent == []


@pytest.mark.asyncio
async def test_an_identifier_type_outside_the_profile_is_refused(onboarding, db):
    response = await onboarding.hub.post(
        "/applications",
        {
            "applicant": {
                "entityType": "legalEntity",
                "legalName": "Green Fields",
                "legalIdentifier": {"type": "duns", "value": "1"},
                "country": "PL",
                "contact": {"name": "Anna Nowak", "email": "anna@greenfields.example"},
                "requestedRoles": [],
                "publicAdministration": False,
                "representativeDeclaration": True,
            }
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == "invalid"
    assert await db.scalar(select(func.count()).select_from(tables.Application)) == 0


@pytest.mark.asyncio
async def test_no_application_is_kept_when_the_confirmation_email_cannot_be_sent(onboarding, db):
    onboarding.mailer.down = True

    response = await onboarding.hub.post(
        "/applications",
        {
            "applicant": {
                "entityType": "legalEntity",
                "legalName": "Green Fields",
                "legalIdentifier": {"type": "vat", "value": "PL5260250274"},
                "country": "PL",
                "contact": {"name": "Anna Nowak", "email": "anna@greenfields.example"},
                "requestedRoles": [],
                "publicAdministration": False,
                "representativeDeclaration": True,
            }
        },
    )

    assert response.status_code == 503
    assert response.json()["code"] == "mailUnavailable"
    assert await db.scalar(select(func.count()).select_from(tables.Application)) == 0


@pytest.mark.asyncio
async def test_confirming_the_email_creates_the_applicants_account_once(onboarding):
    receipt = await onboarding.apply()

    first = await onboarding.confirm(receipt)
    again = await onboarding.confirm(receipt)

    assert first.status_code == 200 and first.json() == {"reference": receipt["reference"]}
    assert again.json() == {"reference": receipt["reference"]}
    assert onboarding.accounts.users == {"anna@greenfields.example": ("kc-1", receipt["id"])}
    account_mails = [(r, b) for r, s, b in onboarding.mailer.sent if s.startswith("Your account")]
    assert len(account_mails) == 1 and "Temporary-1" in account_mails[0][1]
    app = await onboarding.application(receipt)
    assert app["emailConfirmedAt"]
    assert app["stage"] == "application"
    assert [e["kind"] for e in app["checks"][1]["evidence"]] == ["representativeDeclaration", "emailDomain"]


@pytest.mark.asyncio
async def test_an_unknown_or_expired_confirmation_link_is_refused(onboarding, db):
    receipt = await onboarding.apply()
    await db.execute(update(tables.EmailConfirmation).values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
    await db.commit()

    unknown = await onboarding.hub.post("/applications/email-confirmations", {"token": "nonsense"})
    expired = await onboarding.confirm(receipt)

    for response in (unknown, expired):
        assert response.status_code == 404
        assert response.json() == {"code": "invalidToken", "message": "The confirmation link is invalid or has expired."}


@pytest.mark.asyncio
async def test_an_email_address_serves_the_account_of_one_application_only(onboarding):
    first = await onboarding.apply()
    second = await onboarding.apply(name="Other Farm")
    assert (await onboarding.confirm(first)).status_code == 200

    response = await onboarding.confirm(second)

    assert response.status_code == 409
    assert response.json()["code"] == "accountExists"
    assert "emailConfirmedAt" not in await onboarding.application(second)


# ── Accession agreement ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_accepting_the_agreement_completes_the_application_and_starts_the_decision_deadline(onboarding, monkeypatch):
    friday = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
    receipt = await onboarding.apply()
    unconfirmed = await onboarding.accept(receipt)
    await onboarding.confirm(receipt)
    monkeypatch.setattr(service, "now", lambda: friday)

    stranger = await onboarding.hub.sign_in(user("applicant", application_id="someone-else")).post(
        f"/applications/{receipt['id']}/agreement", {"version": "0.2-draft", "signedBy": "Anna Nowak"}
    )
    outdated = await onboarding.accept(receipt, version="0.0")
    unsigned = await onboarding.accept(receipt, signedBy=" ")
    accepted = await onboarding.accept(receipt)

    assert (unconfirmed.status_code, unconfirmed.json()["code"]) == (409, "emailUnconfirmed")
    assert (stranger.status_code, stranger.json()["message"]) == (403, "Only the applicant may do this.")
    assert (outdated.status_code, outdated.json()["code"]) == (409, "version")
    assert (unsigned.status_code, unsigned.json()["message"]) == (422, "State who signs the agreement.")
    assert accepted.status_code == 200
    app = accepted.json()
    assert app["stage"] == "verification"
    assert app["agreement"] == {"version": "0.2-draft", "acceptedAt": "2026-12-11T10:00:00.000Z", "signedBy": "Anna Nowak"}
    assert app["decisionDueAt"] == "2026-12-25T10:00:00.000Z"
    assert [e["kind"] for e in app["checks"][2]["evidence"]] == ["signedAgreement"]


@pytest.mark.asyncio
async def test_substantial_assurance_needs_a_qualified_signature_or_the_register(onboarding):
    receipt = await onboarding.apply(publicAdministration=True)
    await onboarding.confirm(receipt)

    plain = await onboarding.accept(receipt)
    with_register = await onboarding.accept(receipt, registerAuthority=True)

    assert (plain.status_code, plain.json()["code"]) == (422, "assurance")
    assert with_register.status_code == 200
    assert with_register.json()["agreement"]["registerAuthority"] is True
    assert [e["kind"] for e in with_register.json()["checks"][1]["evidence"]] == [
        "representativeDeclaration",
        "emailDomain",
        "registerAuthority",
    ]


def signed_copy(content: bytes = b"%PDF-1.7 signed", name: str = "agreement.pdf") -> dict:
    return {"fileName": name, "content": base64.b64encode(content).decode()}


@pytest.mark.asyncio
async def test_the_issuer_verifies_the_uploaded_signed_copy(onboarding, issuer):
    receipt = await onboarding.apply(publicAdministration=True)
    await onboarding.confirm(receipt)
    for broken in (signed_copy(b"<html>"), {"fileName": "a.pdf", "content": "%%%"}, signed_copy(b"%PDF-" + b"0" * 10 * 1024 * 1024)):
        refused = await onboarding.accept(receipt, signedCopy=broken)
        assert (refused.status_code, refused.json()["code"]) == (422, "signedCopy")
    accepted = await onboarding.accept(receipt, signedCopy=signed_copy(name="umowa «1».pdf"))
    assert accepted.json()["agreement"]["qualifiedSignatureFile"] == "umowa «1».pdf"
    path = f"/applications/{receipt['id']}/agreement/signed-copy"

    for caller in (onboarding.applicant(receipt), ISSUER, ADMISSION):
        copy = await onboarding.hub.sign_in(caller).get(path)
        assert (copy.status_code, copy.content, copy.headers["content-type"]) == (200, b"%PDF-1.7 signed", "application/pdf")
        assert copy.headers["content-disposition"].startswith("attachment;") and copy.headers["x-content-type-options"] == "nosniff"
    assert (await onboarding.hub.sign_in(user("applicant", application_id="other")).get(path)).status_code == 403


@pytest.mark.asyncio
async def test_substantial_assurance_rests_on_what_the_issuer_verified(onboarding, issuer, db):
    receipt = await onboarding.apply(publicAdministration=True)
    await onboarding.confirm(receipt)
    await onboarding.accept(receipt, registerAuthority=True)
    for check in ("existence", "authorisation", "agreement"):
        assert (await onboarding.check(receipt, check)).status_code == 200
    decision = f"/applications/{receipt['id']}/decision"

    unverified = await onboarding.hub.sign_in(ADMISSION).post(decision, {"outcome": "approved"})
    assert (unverified.status_code, unverified.json()["code"]) == (409, "assuranceEvidence")
    assert (await onboarding.check(receipt, "agreement", substantialEvidence="qualifiedSignature")).json()["code"] == "noSignedCopy"
    assert (await onboarding.check(receipt, "existence", substantialEvidence="registerAuthority")).json()["code"] == "substantialEvidence"
    failed = await onboarding.check(receipt, "authorisation", "failed", note="No", substantialEvidence="registerAuthority")
    assert failed.json()["code"] == "substantialEvidence"
    verified = (await onboarding.check(receipt, "authorisation", substantialEvidence="registerAuthority")).json()
    assert verified["checks"][1]["substantialEvidence"] == "registerAuthority"
    assert verified["checks"][1]["evidence"][-1]["kind"] == "registerAuthority"

    approved = (await onboarding.hub.sign_in(ADMISSION).post(decision, {"outcome": "approved"})).json()
    assert (await db.get(tables.Participant, UUID(approved["participantId"]))).assurance_level == "substantial"


@pytest.mark.asyncio
async def test_a_new_acceptance_has_to_be_verified_again(onboarding, issuer):
    receipt = await onboarding.complete()
    await onboarding.check(receipt, "agreement")
    await onboarding.check(receipt, "authorisation")

    same = (await onboarding.accept(receipt)).json()
    assert [c["status"] for c in same["checks"][:3]] == ["pending", "passed", "pending"]
    other = (await onboarding.accept(receipt, signedBy="Piotr Nowak")).json()
    assert [c["status"] for c in other["checks"][:3]] == ["pending", "pending", "pending"]


# ── Who sees which application ────────────────────────────────────


@pytest.mark.asyncio
async def test_applications_are_visible_by_role(onboarding, issuer, db):
    mine = await onboarding.apply()
    other = await onboarding.apply(name="Other Farm", email="piotr@other.example")
    community = await seed.participant(db, "Dairy Initiative")
    await seed.appointment(db, community, "communityRegistration")
    await db.execute(
        update(tables.Application).where(tables.Application.reference == other["reference"]).values(source="community", community_id=community.id)
    )
    await db.commit()
    hub = onboarding.hub

    applicant = hub.sign_in(onboarding.applicant(mine))
    own_list = (await applicant.get("/applications")).json()
    foreign = await applicant.get(f"/applications/{other['id']}")
    member_registrar = hub.sign_in(user("community", community_id=str(community.id)))
    community_list = (await member_registrar.get("/applications")).json()
    stranger_list = (await hub.sign_in(user("participant", participant_id="nobody")).get("/applications")).json()
    issuer_list = (await hub.sign_in(ISSUER).get("/applications")).json()
    anonymous = await hub.sign_in(None).get("/applications")

    assert [a["id"] for a in own_list["items"]] == [mine["id"]]
    assert (foreign.status_code, foreign.json()["message"]) == (403, "You may not see this application.")
    assert [a["id"] for a in community_list["items"]] == [other["id"]]
    assert community_list["items"][0]["source"] == {"kind": "community", "communityId": str(community.id), "communityName": "Dairy Initiative"}
    assert stranger_list == {"items": [], "total": 0}
    assert issuer_list["total"] == 2
    assert anonymous.status_code == 401


@pytest.mark.asyncio
async def test_the_application_list_filters_and_sorts_newest_first(onboarding):
    first = await onboarding.apply(name="Alpha Farm")
    second = await onboarding.complete(name="Beta Farm", email="beta@example.org")
    hub = onboarding.hub.sign_in(ADMISSION)

    everything = (await hub.get("/applications")).json()
    verification = (await hub.get("/applications?stage=verification&stage=decision")).json()
    by_name = (await hub.get("/applications?q=alpha")).json()
    by_reference = (await hub.get(f"/applications?q={second['reference']}")).json()
    community = (await hub.get("/applications?source=community")).json()

    assert [a["id"] for a in everything["items"]] == [second["id"], first["id"]]
    assert [a["id"] for a in verification["items"]] == [second["id"]]
    assert [a["id"] for a in by_name["items"]] == [first["id"]]
    assert [a["id"] for a in by_reference["items"]] == [second["id"]]
    assert community["total"] == 0


@pytest.mark.asyncio
async def test_an_unknown_application_is_not_found(onboarding):
    hub = onboarding.hub.sign_in(ADMISSION)

    for path in ("/applications/not-an-id", "/applications/00000000-0000-0000-0000-000000000000"):
        response = await hub.get(path)
        assert response.status_code == 404
        assert response.json() == {"code": "notFound", "message": "Application not found."}


# ── Checks and registry lookups ───────────────────────────────────


@pytest.mark.asyncio
async def test_the_issuer_records_the_checks_and_the_application_moves_to_the_decision(onboarding, issuer):
    early = await onboarding.apply(name="Early Farm", email="early@example.org")
    receipt = await onboarding.complete()

    too_early = await onboarding.check(early, "existence")
    did = await onboarding.check(receipt, "didControl")
    silent_failure = await onboarding.check(receipt, "authorisation", "failed")
    by_participant = await onboarding.hub.sign_in(user("participant")).put(f"/applications/{receipt['id']}/checks/existence", {"status": "passed"})
    existence = await onboarding.check(receipt, "existence", evidence=[{"kind": "registerEntry", "summary": "Active in KRS."}])
    await onboarding.check(receipt, "authorisation", "failed", note="The signatory is not in the register.")
    last = await onboarding.check(receipt, "agreement")

    assert (too_early.status_code, too_early.json()["code"]) == (409, "stage")
    assert (did.status_code, did.json()["message"]) == (422, "DID control is proven by the applicant in the set-up step (3.3).")
    assert (silent_failure.status_code, silent_failure.json()["message"]) == (422, "State why the check failed.")
    assert by_participant.status_code == 403
    checked = existence.json()["checks"][0]
    assert existence.json()["stage"] == "verification"
    assert (checked["status"], checked["confirmedBy"], checked["checkedBy"]) == ("passed", "issuer", "PCSS issuer service")
    assert checked["evidence"][-1]["kind"] == "registerEntry"
    app = last.json()
    assert app["stage"] == "decision"
    assert [(c["id"], c["status"]) for c in app["checks"]] == [
        ("existence", "passed"),
        ("authorisation", "failed"),
        ("agreement", "passed"),
        ("didControl", "pending"),
    ]
    assert app["checks"][1]["note"] == "The signatory is not in the register."


@pytest.mark.asyncio
async def test_checks_need_an_appointed_issuer(onboarding):
    receipt = await onboarding.complete()

    response = await onboarding.check(receipt, "existence")

    assert (response.status_code, response.json()["code"]) == (403, "forbidden")


@pytest.mark.asyncio
async def test_a_registry_lookup_is_recorded_and_says_that_no_register_is_connected(onboarding, issuer, db):
    body = {"identifier": {"type": "vat", "value": "PL5260250274"}, "country": "PL"}

    refused = await onboarding.hub.sign_in(user("applicant")).post("/registry-lookups", body)
    response = await onboarding.hub.sign_in(ISSUER).post("/registry-lookups", body)

    assert refused.status_code == 403
    assert response.status_code == 200
    result = response.json()
    assert result["found"] is False
    assert result["identifier"] == body["identifier"]
    assert "consult the register directly" in result["register"]
    lookup = await db.scalar(select(tables.RegistryLookup))
    assert (lookup.provider, lookup.identifier_value, lookup.checked_by_user_id) == ("manual", "PL5260250274", ISSUER.user.id)


# ── Decision ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_approval_needs_the_admission_function_and_the_first_three_checks(onboarding, issuer, db):
    receipt = await onboarding.complete()
    await onboarding.check(receipt, "existence")
    path = f"/applications/{receipt['id']}/decision"

    steering = await onboarding.hub.sign_in(STEERING).post(path, {"outcome": "approved"})
    incomplete = await onboarding.hub.sign_in(ADMISSION).post(path, {"outcome": "approved"})
    await onboarding.check(receipt, "authorisation")
    await onboarding.check(receipt, "agreement")
    approved = await onboarding.hub.sign_in(ADMISSION).post(path, {"outcome": "approved"})
    again = await onboarding.hub.sign_in(ADMISSION).post(path, {"outcome": "rejected", "reason": "Too late."})

    assert (steering.status_code, steering.json()["code"]) == (403, "wrongFunction")
    assert incomplete.status_code == 409
    assert incomplete.json() == {"code": "checksIncomplete", "message": "The issuer has not passed these checks yet: authorisation, agreement."}
    assert approved.status_code == 200
    app = approved.json()
    assert app["stage"] == "setup"
    assert (app["decision"]["outcome"], app["decision"]["decidedBy"]) == ("approved", "Admission function")
    participant = await db.get(tables.Participant, UUID(app["participantId"]))
    assert (participant.status, participant.legal_name, participant.did, participant.assurance_level) == (
        "onboarding",
        "Green Fields Sp. z o.o.",
        None,
        "basic",
    )
    assert onboarding.accounts.participants == {"kc-1": app["participantId"]}
    assert (again.status_code, again.json()["code"]) == (409, "stage")
    directory = (await onboarding.hub.sign_in(None).get("/directory")).json()
    assert [e["name"] for e in directory["items"]] == ["PCSS"]


@pytest.mark.asyncio
async def test_a_rejection_states_its_reason(onboarding):
    receipt = await onboarding.apply()
    path = f"/applications/{receipt['id']}/decision"

    without_reason = await onboarding.hub.sign_in(ADMISSION).post(path, {"outcome": "rejected", "reason": " "})
    rejected = await onboarding.hub.sign_in(ADMISSION).post(path, {"outcome": "rejected", "reason": "Not an agricultural business."})

    assert without_reason.status_code == 422
    assert without_reason.json() == {"code": "reasonRequired", "message": "A rejection states its reason (3.3)."}
    assert rejected.status_code == 200
    assert rejected.json()["stage"] == "rejected"
    assert rejected.json()["decision"]["reason"] == "Not an agricultural business."
    assert "participantId" not in rejected.json()
    after = await onboarding.accept(receipt)
    assert (after.status_code, after.json()["code"]) == (409, "stage")
