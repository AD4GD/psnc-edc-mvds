"""Set-up, issuance and testing (3.3 steps 4 to 6)."""
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

import pytest
import pytest_asyncio
from api.core.settings import ProjectSettings
from api.v2 import db as tables
from api.v2.app import app as api_v2
from api.v2.credentials import status_list
from api.v2.did import get_did_resolver
from api.v2.identities import Identity, governing_authority
from api.v2.services import issuing, maintenance
from api.v2.services.conformance import get_conformance_tester
from api.v2.services.hosting import get_hosting
from api.v2.wallets import get_wallets
from sqlalchemy import func, select, update

from . import seed
from .conftest import ADMISSION, ISSUER, ISSUER_ID, user
from .fakes import DID, FakeHosting, FakeResolver, FakeTester, FakeWallets, HolderKey, HubSigner, header_of, in_minutes
from .v2_applications_test import Onboarding, onboarding  # noqa: F401

ALL_TYPES = {"credentialTypes": list(issuing.FRAMEWORK_CREDENTIALS), "population": "All participants"}
DSP = "https://connector.greenfields.example/api/dsp"
WALLET = "https://connector.greenfields.example/api/credentials/v1/participants/greenfields"


@dataclass
class DataSpace:
    onboarding: Onboarding
    resolver: FakeResolver
    wallets: FakeWallets
    hosting: FakeHosting
    tester: FakeTester
    signers: dict[str, HubSigner]
    issuer: tables.Participant

    @property
    def hub(self):
        return self.onboarding.hub

    @property
    def issuer_user(self):
        return user("issuer", issuer_id=str(self.issuer.id))

    def as_member(self, participant):
        return self.hub.sign_in(user("participant", participant_id=str(participant.id)))

    async def maintain(self, sessions) -> None:
        await maintenance.run_once(sessions, self.wallets, self.hosting, self.onboarding.mailer, self.hub.catalogue)

    async def admitted(self, **applicant) -> dict:
        receipt = await self.onboarding.complete(**applicant)
        for check in ("existence", "authorisation", "agreement"):
            assert (await self.onboarding.check(receipt, check)).status_code == 200
        decision = await self.hub.sign_in(ADMISSION).post(f"/applications/{receipt['id']}/decision", {"outcome": "approved"})
        assert decision.status_code == 200, decision.text
        return receipt

    def as_applicant(self, receipt: dict):
        return self.hub.sign_in(self.onboarding.applicant(receipt))

    async def set_up(self, receipt: dict, **change):
        body = {"mode": "own", "did": DID, "dspEndpoint": DSP, "credentialService": WALLET, **change}
        return await self.as_applicant(receipt).put(f"/applications/{receipt['id']}/setup", body)

    async def challenge(self, receipt: dict):
        return await self.as_applicant(receipt).post(f"/applications/{receipt['id']}/did-challenge")

    async def prove(self, receipt: dict, jws: str):
        return await self.as_applicant(receipt).post(f"/applications/{receipt['id']}/did-proof", {"jws": jws})

    async def member(self, did: str = DID, **applicant) -> dict:
        """An applicant with a proven DID of its own and an issued credential."""
        receipt = await self.admitted(**applicant)
        assert (await self.set_up(receipt, did=did)).status_code == 200
        challenge = (await self.challenge(receipt)).json()
        key = HolderKey()
        self.resolver.documents[did] = key.document(did)
        response = await self.prove(receipt, key.jws(claims_for(challenge), kid=f"{did}#key-1"))
        assert response.status_code == 200, response.text
        return response.json()


def claims_for(challenge: dict, **change) -> dict:
    return {"iss": challenge["did"], "aud": challenge["audience"], "nonce": challenge["challenge"], "exp": in_minutes(5), **change}


def provider(fake):
    return lambda: fake


@pytest_asyncio.fixture
async def space(onboarding, db, monkeypatch):  # noqa: F811
    signers = {did: HubSigner(did) for did in (ProjectSettings.issuer_did, governing_authority().did)}
    monkeypatch.setattr(Identity, "signer", property(lambda self: signers[self.did]))
    issuer = await seed.participant(db, "PCSS", did=ProjectSettings.issuer_did, id=ISSUER_ID)
    await seed.appointment(db, issuer, "issuer", scope=ALL_TYPES)
    fakes = FakeResolver(), FakeWallets(), FakeHosting(), FakeTester()
    for dependency, fake in zip((get_did_resolver, get_wallets, get_hosting, get_conformance_tester), fakes):
        api_v2.dependency_overrides[dependency] = provider(fake)
    return DataSpace(onboarding, *fakes, signers, issuer)


# ── An own DID ────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("algorithm, key_id", [("ES256", "#key-1"), ("EdDSA", f"{DID}#key-1"), ("ES256", "key-1")])
async def test_a_proven_did_receives_the_membership_credential_without_a_manual_step(space, db, algorithm, key_id):
    receipt = await space.admitted()
    saved = (await space.set_up(receipt)).json()
    assert saved["setup"] == {"mode": "own", "did": DID, "dspEndpoint": DSP, "credentialService": WALLET}

    challenge = (await space.challenge(receipt)).json()
    assert challenge["did"] == DID and challenge["audience"] == ProjectSettings.issuer_did
    key = HolderKey(algorithm)
    space.resolver.documents[DID] = key.document(key_id=key_id)
    app = (await space.prove(receipt, key.jws(claims_for(challenge)))).json()

    assert app["stage"] == "testing" and app["didVerifiedAt"]
    control = app["checks"][3]
    assert (control["id"], control["status"], control["confirmedBy"]) == ("didControl", "passed", "issuer")
    assert control["evidence"][0]["summary"] == f"Challenge signed with a key from the DID document of {DID}."

    credential = await db.get(tables.Credential, UUID(app["credentialId"]))
    payload = space.signers[ProjectSettings.issuer_did].verify(credential.jwt)
    assert header_of(credential.jwt)["typ"] == "vc+jwt"
    assert payload["type"] == ["VerifiableCredential", "MembershipCredential"]
    assert payload["jti"] == f"urn:uuid:{credential.id}"
    assert payload["credentialSubject"] == {
        "id": DID,
        "legalName": "Green Fields Sp. z o.o.",
        "legalIdentifier": {"type": "vat", "value": "PL5260250274"},
        "country": "PL",
        "dataSpace": "ceads",
        "profileVersion": payload["credentialSubject"]["profileVersion"],
        "assuranceLevel": "basic",
    }
    assert [s["statusPurpose"] for s in payload["credentialStatus"]] == ["revocation", "suspension"]
    assert [p.credential_id for p in space.wallets.offered] == [app["credentialId"]]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change, code, message",
    [
        ({"did": "did:key:z6Mk"}, "didMethod", "The DID must use a permitted method: did:web (9.1, P24)."),
        ({"did": "connector.example"}, "didMethod", "The DID must use a permitted method: did:web (9.1, P24)."),
        ({"did": "did:web:a.example/x?y"}, "invalid", "did:web:a.example/x?y is not a valid DID (9.1)."),
        ({"did": "did:web:a.example:..:x"}, "invalid", "did:web:a.example:..:x is not a valid DID (9.1)."),
        ({"dspEndpoint": "http://a.example/dsp"}, "invalid", "Endpoints must be HTTPS URLs (13.2)."),
        ({"credentialService": "https://user:pw@a.example"}, "invalid", "Endpoints must be HTTPS URLs (13.2)."),
    ],
)
async def test_a_setup_that_breaks_the_rules_is_refused(space, change, code, message):
    receipt = await space.admitted()

    response = await space.set_up(receipt, **change)

    assert response.status_code == 422
    assert response.json() == {"code": code, "message": message}


@pytest.mark.asyncio
async def test_setup_follows_the_decision_and_belongs_to_the_applicant(space):
    receipt = await space.onboarding.complete()
    early = await space.set_up(receipt)
    assert (early.status_code, early.json()["code"]) == (409, "stage")

    space.hub.sign_in(ISSUER)
    for call in (space.hub.put(f"/applications/{receipt['id']}/setup", {"mode": "own", "did": DID, "dspEndpoint": DSP, "credentialService": WALLET}),
                 space.hub.post(f"/applications/{receipt['id']}/did-challenge"),
                 space.hub.post(f"/applications/{receipt['id']}/did-proof", {"jws": "a.b.c"}),
                 space.hub.post(f"/applications/{receipt['id']}/conformance-tests")):
        response = await call
        assert (response.status_code, response.json()["message"]) == (403, "Only the applicant may do this.")


@pytest.mark.asyncio
async def test_a_proof_that_does_not_show_control_of_the_did_is_refused(space, db):
    receipt = await space.admitted()
    assert (await space.prove(receipt, "a.b.c")).json()["code"] == "noChallenge"
    assert (await space.challenge(receipt)).json() == {"code": "stage", "message": "Register your own DID first."}
    await space.set_up(receipt)
    challenge = (await space.challenge(receipt)).json()
    key, other = HolderKey(), HolderKey()
    proof = claims_for(challenge)

    async def refused(jws: str) -> str:
        response = await space.prove(receipt, jws)
        assert (response.status_code, response.json()["code"]) == (422, "invalidProof")
        return response.json()["message"]

    assert "cannot be read" in await refused(key.jws(proof))
    space.resolver.documents[DID] = key.document()
    assert "compact JWS" in await refused("not a jws")
    assert "does not match" in await refused(other.jws(proof))
    assert "does not list the key" in await refused(key.jws(proof, kid=f"{DID}#key-2"))
    assert "does not list the key" in await refused(key.jws(proof, kid="did:web:other.example#key-1"))
    assert "EdDSA" in await refused(key.jws(proof, alg="none"))
    assert "does not match" in await refused(key.jws(proof, alg="EdDSA"))
    assert "nonce" in await refused(key.jws({**proof, "nonce": "guessed"}))
    assert " aud" in await refused(key.jws({**proof, "aud": "did:web:other.example"}))
    assert " iss" in await refused(key.jws({**proof, "iss": "did:web:other.example"}))
    assert "expired" in await refused(key.jws({**proof, "exp": in_minutes(-1)}))

    await db.execute(update(tables.DidChallenge).values(expires_at=func.now() - timedelta(minutes=1)))
    await db.commit()
    late = await space.prove(receipt, key.jws(proof))
    assert (late.status_code, late.json()["message"]) == (409, "The challenge has expired. Request a new one.")
    assert (await space.onboarding.application(receipt))["stage"] == "setup"
    assert not await db.scalar(select(func.count()).select_from(tables.Credential))


@pytest.mark.asyncio
async def test_a_changed_setup_needs_a_new_challenge(space):
    receipt = await space.admitted()
    await space.set_up(receipt)
    old = (await space.challenge(receipt)).json()
    await space.set_up(receipt, did="did:web:other.example")

    assert (await space.prove(receipt, HolderKey().jws(claims_for(old)))).json()["code"] == "noChallenge"


@pytest.mark.asyncio
async def test_a_did_belongs_to_one_participant(space):
    await space.member()
    second = await space.admitted(name="Second", email="second@example.org")

    response = await space.set_up(second)

    assert (response.status_code, response.json()["code"]) == (409, "didTaken")


# ── Hosting ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_hosted_participant_is_set_up_and_receives_its_credential(space, db):
    host = await seed.participant(db, "Host")
    receipt = await space.admitted()
    path = f"/applications/{receipt['id']}/setup"
    body = {"mode": "hosted", "hostingProviderId": str(host.id), "acceptHostingAgreement": True}

    unknown = await space.as_applicant(receipt).put(path, body)
    assert (unknown.status_code, unknown.json()["code"]) == (422, "hostingProvider")
    await seed.appointment(db, host, "hostingProvider")
    unsigned = await space.hub.put(path, {**body, "acceptHostingAgreement": False})
    assert unsigned.json() == {"code": "hostingAgreement", "message": "The hosting agreement must be accepted (8.1)."}
    space.hosting.down = True
    down = await space.hub.put(path, body)
    assert (down.status_code, down.json()["code"]) == (503, "hostingUnavailable")
    assert (await space.onboarding.application(receipt))["stage"] == "setup"

    space.hosting.down = False
    app = (await space.as_applicant(receipt).put(path, body)).json()

    did = app["setup"].pop("did")
    assert app["setup"].pop("hostingAgreementAcceptedAt")
    assert app["setup"] == {"mode": "hosted", "hostingProviderId": str(host.id), "hostingProviderName": "Host", "provisioning": "ready"}
    assert app["stage"] == "testing"
    [parcel] = space.wallets.stored
    assert parcel.hosted and parcel.holder_did == did
    credential = await db.get(tables.Credential, UUID(app["credentialId"]))
    assert credential.delivery == "delivered"
    recipient, subject, mail = space.onboarding.mailer.sent[-1]
    assert (recipient, subject) == ("anna@greenfields.example", "Your hosted connector")
    assert "Temporary-2" in mail


@pytest.mark.asyncio
async def test_a_hosted_connector_is_removed_when_the_setup_cannot_be_recorded(space, db, monkeypatch):
    host = await seed.participant(db, "Host")
    await seed.appointment(db, host, "hostingProvider")
    receipt = await space.admitted()

    async def fail(*_):
        raise RuntimeError("connection lost")

    monkeypatch.setattr("api.v2.services.setup._record_control", fail)
    with pytest.raises(RuntimeError):
        await space.as_applicant(receipt).put(
            f"/applications/{receipt['id']}/setup", {"mode": "hosted", "hostingProviderId": str(host.id), "acceptHostingAgreement": True}
        )

    assert space.hosting.removed == space.hosting.created != []


# ── Issuance ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_an_issuance_that_failed_is_repeated(space, sessions, db):
    signer = space.signers[ProjectSettings.issuer_did]
    signer.down = True
    app = await space.member()
    assert app["stage"] == "issuance" and "credentialId" not in app
    assert not await db.scalar(select(func.count()).select_from(tables.StatusEntry))

    signer.down = False
    await space.maintain(sessions)

    app = await space.onboarding.application(app)
    assert app["stage"] == "testing" and app["credentialId"]
    assert len(space.wallets.offered) == 1


@pytest.mark.asyncio
async def test_a_failed_delivery_is_repeated_only_after_the_interval(space, sessions, db):
    space.wallets.down = True
    app = await space.member()
    assert app["stage"] == "testing"

    space.wallets.down = False
    await space.maintain(sessions)
    assert space.wallets.offered == []

    await db.execute(update(tables.Credential).values(delivery_attempted_at=func.now() - timedelta(hours=1)))
    await db.commit()
    await space.maintain(sessions)
    assert [p.credential_id for p in space.wallets.offered] == [app["credentialId"]]


@pytest.mark.asyncio
async def test_no_credential_is_issued_outside_the_scope_of_the_appointment(space, db):
    await db.execute(update(tables.Appointment).values(scope={"credentialTypes": ["FederatedCatalogCredential"]}))
    await db.commit()

    assert (await space.member())["stage"] == "issuance"


@pytest.mark.asyncio
async def test_the_governing_authority_issues_the_membership_of_the_issuer(space, db):
    issuer = await db.get(tables.Participant, space.issuer.id)
    credential = await issuing.issue_membership(db, issuer)
    await db.commit()

    authority = governing_authority().did
    assert credential.issuer_id is None and credential.issuer_did == authority
    assert space.signers[authority].verify(credential.jwt)["issuer"] == authority
    assert {e.status_list.issuer_did for e in credential.status_entries} == {authority}


@pytest.mark.asyncio
async def test_a_full_status_list_is_followed_by_a_new_one(space, db):
    await space.member()
    await db.execute(update(tables.StatusList).values(next_index=status_list.MIN_SIZE))
    await db.commit()

    await space.member(did="did:web:second.example", name="Second", email="second@example.org")

    lists = (await db.scalars(select(tables.StatusList).execution_options(populate_existing=True))).all()
    assert sorted((item.purpose, item.next_index) for item in lists) == [
        ("revocation", 1), ("revocation", status_list.MIN_SIZE), ("suspension", 1), ("suspension", status_list.MIN_SIZE)]


# ── Conformance test ──────────────────────────────────────────────


@pytest.mark.asyncio
async def test_the_conformance_test_activates_the_participant(space):
    app = await space.member()
    path = f"/applications/{app['id']}/conformance-tests"
    assert (await space.hub.get("/directory", params={"q": "Green"})).json()["total"] == 0

    space.tester.failing = "walletPresents"
    failed = (await space.as_applicant(app).post(path)).json()
    assert failed["stage"] == "testing" and failed["conformance"]["passed"] is False

    space.tester.down = True
    unavailable = await space.as_applicant(app).post(path)
    assert (unavailable.status_code, unavailable.json()["code"]) == (503, "conformanceUnavailable")

    space.tester.down, space.tester.failing = False, None
    passed = (await space.as_applicant(app).post(path)).json()

    assert passed["stage"] == "active"
    assert passed["activatedAt"] == passed["conformance"]["ranAt"]
    subject = space.tester.subjects[-1]
    assert (subject.did, subject.dsp_endpoint, subject.credential_service, subject.hosted) == (DID, DSP, WALLET, False)
    [entry] = (await space.hub.get("/directory", params={"q": "Green"})).json()["items"]
    assert entry["did"] == DID and entry["listedSince"] == passed["activatedAt"]
    again = await space.as_applicant(app).post(path)
    assert (again.status_code, again.json()["code"]) == (409, "stage")


@pytest.mark.asyncio
async def test_a_community_runs_the_test_for_its_own_members_only(space, db):
    app = await space.member()
    community = await seed.participant(db, "Community")
    await seed.appointment(db, community, "communityRegistration")
    await db.execute(update(tables.Application).values(source="community", community_id=community.id))
    await db.commit()
    path = f"/applications/{app['id']}/conformance-tests"

    other = await space.hub.sign_in(user("community", community_id="0b9c1c0e-5d0b-4a27-8b5b-3f8f7d1f4b11")).post(path)
    own = await space.hub.sign_in(user("community", community_id=str(community.id))).post(path)

    assert (other.status_code, own.status_code) == (403, 200)
    assert own.json()["stage"] == "active"
