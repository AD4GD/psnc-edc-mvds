"""Delegation (P23) and access authorization (P28)."""
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.v2 import db as tables
from api.v2.clock import now
from api.v2.profile import profile
from sqlalchemy import update

from . import seed
from .conftest import ADMISSION, user
from .fakes import HolderKey, payload_of
from .v2_applications_test import onboarding  # noqa: F401
from .v2_issued_credentials_test import bits
from .v2_participation_test import approved_change, exclude, in_days, suspend
from .v2_setup_test import space  # noqa: F401

SOIL = {"offerings": ["urn:offer:soil"]}
SOIL_AND_YIELD = {"offerings": ["urn:offer:soil", "urn:offer:yield"]}


class Members:
    """A provider, a consumer and a third member, each with its MembershipCredential."""

    def __init__(self, space, provider, consumer, third):  # noqa: F811
        self.space, self.hub = space, space.hub
        self.provider, self.consumer, self.third = provider, consumer, third

    def as_(self, participant):
        return self.space.as_member(participant)

    async def set_mechanism(self, mechanism: str) -> None:
        response = await self.as_(self.provider).put(f"/participants/{self.provider.id}/access-mechanism", {"mechanism": mechanism})
        assert response.status_code == 200, response.text

    async def ask(self, **change):
        body = {"providerDid": self.provider.did, "data": SOIL_AND_YIELD, "purpose": "Yield forecast", "validUntil": in_days(90), **change}
        return await self.as_(self.consumer).post("/access-requests", body)

    async def decide(self, request: dict, **change):
        body = {"outcome": "approved", "data": SOIL_AND_YIELD, "validUntil": request["validUntil"], **change}
        return await self.as_(self.provider).post(f"/access-requests/{request['id']}/decision", body)

    async def authorization(self, **decision) -> dict:
        approved = await self.decide((await self.ask()).json(), **decision)
        assert approved.status_code == 200, approved.text
        [found] = [a for a in await self.authorizations(self.provider) if a["requestId"] == approved.json()["id"]]
        return found

    async def authorizations(self, participant, **params) -> list[dict]:
        response = await self.as_(participant).get("/access-authorizations", params=params)
        assert response.status_code == 200, response.text
        return response.json()["items"]

    async def pass_on(self, original: dict, **change):
        body = {"recipientDid": self.third.did, "data": SOIL, "validUntil": in_days(60), **change}
        return await self.as_(self.consumer).post(f"/access-authorizations/{original['id']}/grants", body)


@pytest_asyncio.fixture
async def members(space, db):  # noqa: F811
    return Members(space, *[await seed.member(db, name) for name in ("Provider", "Consumer", "Third")])


# ── Requests and decisions ────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change, code",
    [
        ({"providerDid": "did:web:nobody.example"}, "provider"),
        ({"providerDid": "did:web:consumer.example"}, "provider"),
        ({"data": {"offerings": []}}, "scope"),
        ({"purpose": " "}, "purpose"),
        ({"validUntil": in_days(300)}, "validity"),
        ({"validUntil": in_days(-1)}, "validity"),
    ],
)
async def test_an_access_request_that_breaks_the_rules_is_refused(members, change, code):
    response = await members.ask(**change)

    assert (response.status_code, response.json()["code"]) == (422, code)


@pytest.mark.asyncio
async def test_the_consumer_learns_of_an_approval_once_it_has_taken_effect(members):
    request = (await members.ask()).json()
    assert (request["status"], request["decidedIn"]) == ("pending", "portal")
    assert (await members.ask()).json()["code"] == "pending"
    assert (await members.decide(request)).json()["code"] == "mechanism"
    await members.set_mechanism("policy")
    approved = (await members.decide(request, data=SOIL)).json()
    assert approved["status"] == "approved" and approved["authorizationId"]

    async def as_consumer() -> dict:
        [shown] = (await members.as_(members.consumer).get("/access-requests")).json()["items"]
        return shown

    before = await as_consumer()
    assert before["status"] == "pending" and "authorizationId" not in before and "decidedAt" not in before
    assert (await members.hub.get("/access-requests", params={"status": "approved"})).json()["total"] == 0
    assert (await members.ask()).json()["code"] == "pending"
    assert await members.authorizations(members.consumer) == []
    [prepared] = await members.authorizations(members.provider)
    assert (prepared["status"], prepared["mechanism"], prepared["data"]) == ("pendingEffect", "policy", SOIL)
    effect = f"/access-authorizations/{prepared['id']}/effect"
    assert (await members.as_(members.consumer).post(effect)).status_code == 403

    assert (await members.as_(members.provider).post(effect)).json()["status"] == "active"

    assert (await as_consumer())["authorizationId"] == prepared["id"]
    assert [a["status"] for a in await members.authorizations(members.consumer)] == ["active"]
    assert (await members.as_(members.provider).post(effect)).json()["code"] == "status"
    assert members.space.wallets.offered == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change, code",
    [
        ({"data": {"allOfferings": True}}, "scope"),
        ({"data": {"offerings": ["urn:offer:other"]}}, "scope"),
        ({"data": {"offerings": []}}, "scope"),
        ({"validUntil": in_days(100)}, "validity"),
    ],
)
async def test_an_approval_covers_no_more_than_was_requested(members, change, code):
    await members.set_mechanism("policy")

    response = await members.decide((await members.ask()).json(), **change)

    assert (response.status_code, response.json()["code"]) == (422, code)


@pytest.mark.asyncio
async def test_a_refusal_is_shown_to_the_consumer_and_only_the_provider_decides(members):
    request = (await members.ask()).json()
    path = f"/access-requests/{request['id']}/decision"
    for caller in (members.consumer, members.third):
        assert (await members.as_(caller).post(path, {"outcome": "rejected"})).status_code == 403
    assert (await members.hub.sign_in(ADMISSION).post(path, {"outcome": "rejected"})).status_code == 403
    assert (await members.as_(members.provider).post(path, {"outcome": "rejected", "reason": "Not for resale"})).status_code == 200

    [shown] = (await members.as_(members.consumer).get("/access-requests", params={"status": "rejected"})).json()["items"]
    assert shown["reason"] == "Not for resale"
    assert (await members.decide(request)).json()["code"] == "decided"
    assert (await members.as_(members.third).get("/access-requests")).json()["total"] == 0


@pytest.mark.asyncio
async def test_the_mechanism_stays_while_authorizations_are_in_effect(members):
    await members.set_mechanism("registry")
    authorization = await members.authorization()
    path = f"/participants/{members.provider.id}/access-mechanism"

    assert (await members.as_(members.provider).put(path, {"mechanism": "policy"})).json()["code"] == "inUse"
    withdrawn = await members.hub.post(f"/access-authorizations/{authorization['id']}/withdrawal", {"reason": "Contract ended"})
    assert (withdrawn.json()["status"], withdrawn.json()["reason"]) == ("withdrawn", "Contract ended")
    assert (await members.hub.put(path, {"mechanism": "policy"})).json()["accessMechanism"] == "policy"
    assert (await members.as_(members.consumer).put(path, {"mechanism": "policy"})).status_code == 403


# ── The credential mechanism ──────────────────────────────────────


@pytest.mark.asyncio
async def test_the_credential_mechanism_issues_a_credential_for_the_authorization(members, db):
    await members.set_mechanism("credential")
    authorization = await members.authorization(mayPassOn=True, purpose="Forecast")

    assert (authorization["status"], authorization["mayPassOn"]) == ("active", True)
    credential = await db.get(tables.Credential, UUID(authorization["id"]))
    payload = payload_of(credential.jwt)
    assert payload["type"][1] == "AccessAuthorizationCredential"
    assert payload["credentialSubject"] == {
        "id": members.consumer.did, "provider": members.provider.did, "data": SOIL_AND_YIELD, "purpose": "Forecast", "mayPassOn": True}
    assert credential.valid_until == credential.valid_until.fromisoformat(authorization["validUntil"].replace("Z", "+00:00"))
    assert [p.credential_id for p in members.space.wallets.offered] == [authorization["id"]]

    held = (await members.hub.sign_in(members.space.issuer_user).get(f"/credentials/{authorization['id']}")).json()
    await members.as_(members.provider).post(f"/access-authorizations/{authorization['id']}/withdrawal")
    assert await bits(members.space, held) == {"revocation": True, "suspension": False}


@pytest.mark.asyncio
async def test_a_revoked_authorization_credential_ends_the_authorization(members):
    await members.set_mechanism("credential")
    authorization = await members.authorization()

    await members.hub.sign_in(members.space.issuer_user).post(f"/credentials/{authorization['id']}/revocation", {"reason": "Issued by mistake"})

    [ended] = await members.authorizations(members.provider)
    assert (ended["status"], ended["reason"]) == ("revoked", "Issued by mistake") and ended["endedAt"]


# ── Passing on ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_what_was_passed_on_ends_with_the_original(members, db):
    await members.set_mechanism("credential")
    original = await members.authorization(mayPassOn=True, purpose="Forecast")
    passed = await members.pass_on(original)
    assert passed.status_code == 200, passed.text
    grant = passed.json()
    assert (grant["passedOnFrom"], grant["passedOnBy"]["name"], grant["purpose"], grant["mayPassOn"]) == (original["id"], "Consumer", "Forecast", False)
    subject = payload_of((await db.get(tables.Credential, UUID(grant["id"]))).jwt)["credentialSubject"]
    assert (subject["passedOnBy"], subject["passedOnFrom"]) == (members.consumer.did, f"urn:uuid:{original['id']}")
    assert (await members.pass_on(original)).json()["code"] == "granted"
    assert [a["id"] for a in await members.authorizations(members.consumer, participantId=str(members.consumer.id), side="passer")] == [grant["id"]]

    await members.as_(members.provider).post(f"/access-authorizations/{original['id']}/withdrawal")

    [ended] = await members.authorizations(members.third)
    assert (ended["status"], ended["reason"]) == ("revoked", "The authorization it was passed on from has ended.")
    held = (await members.hub.sign_in(members.space.issuer_user).get(f"/credentials/{grant['id']}")).json()
    assert held["status"] == "revoked" and (await bits(members.space, held))["revocation"]


@pytest.mark.asyncio
async def test_a_grant_stays_within_the_original(members):
    await members.set_mechanism("credential")
    closed = await members.authorization()
    assert (await members.pass_on(closed)).json()["code"] == "passingOn"
    original = await members.authorization(mayPassOn=True, purpose="Forecast")

    for change, code in (
        ({"recipientDid": members.provider.did}, "recipient"),
        ({"recipientDid": "did:web:nobody.example"}, "recipient"),
        ({"data": {"allOfferings": True}}, "scope"),
        ({"validUntil": in_days(120)}, "validity"),
        ({"purpose": "Resale"}, "purpose"),
    ):
        assert (await members.pass_on(original, **change)).json()["code"] == code
    stranger = await members.as_(members.third).post(
        f"/access-authorizations/{original['id']}/grants", {"recipientDid": members.third.did, "data": SOIL, "validUntil": in_days(60)}
    )
    assert stranger.status_code == 403


@pytest.mark.asyncio
async def test_the_participant_that_passed_an_authorization_on_withdraws_it(members):
    await members.set_mechanism("credential")
    original = await members.authorization(mayPassOn=True)
    grant = (await members.pass_on(original)).json()

    withdrawn = (await members.as_(members.consumer).post(f"/access-authorizations/{grant['id']}/withdrawal")).json()

    assert (withdrawn["status"], withdrawn["reason"]) == ("withdrawn", "Withdrawn by the participant that passed it on.")
    assert (await members.hub.post(f"/access-authorizations/{original['id']}/withdrawal")).status_code == 403


# ── Consequences of a measure or a change ─────────────────────────


@pytest.mark.asyncio
async def test_a_suspension_revokes_all_authorizations_of_the_participant(members):
    await members.set_mechanism("credential")
    original = await members.authorization(mayPassOn=True)
    await members.pass_on(original)

    await suspend(members.space, members.provider)

    assert {a["status"] for a in await members.authorizations(members.provider)} == {"revoked"}
    assert (await members.ask()).json()["code"] == "provider"


@pytest.mark.asyncio
async def test_a_changed_did_revokes_the_authorizations_that_name_the_old_one(members):
    await members.set_mechanism("policy")
    authorization = await members.authorization()
    await members.hub.post(f"/access-authorizations/{authorization['id']}/effect")

    await approved_change(members.space, members.consumer, did="did:web:moved.example")

    [ended] = await members.authorizations(members.consumer)
    assert (ended["consumerDid"], ended["status"]) == (members.consumer.did, "revoked")
    assert ended["reason"] == "The DID of the provider or the holder changed (9.1)."


@pytest.mark.asyncio
async def test_an_authorization_expires_by_itself(members, db):
    await members.set_mechanism("credential")
    authorization = await members.authorization()
    await db.execute(update(tables.AccessAuthorization).values(valid_until=now() - timedelta(minutes=1)))
    await db.commit()

    [expired] = await members.authorizations(members.consumer, status="expired")
    assert expired["status"] == "expired" and expired["endedAt"] == expired["validUntil"]
    assert (await members.as_(members.provider).post(f"/access-authorizations/{authorization['id']}/withdrawal")).json()["code"] == "status"


@pytest.mark.asyncio
async def test_a_community_decides_for_its_members(members, db):
    community = await seed.participant(db, "Dairy Initiative")
    await seed.appointment(db, community, "communityRegistration")
    await db.execute(update(tables.Participant).where(tables.Participant.id == members.provider.id).values(member_of_id=community.id))
    await db.commit()
    request = (await members.ask()).json()
    assert request["decidedIn"] == "communityPlatform"
    assert (await members.decide(request)).status_code == 403

    members.hub.sign_in(user("community", community_id=str(community.id)))
    assert (await members.hub.get("/access-requests", params={"communityId": str(community.id)})).json()["total"] == 1
    assert (await members.hub.put(f"/participants/{members.provider.id}/access-mechanism", {"mechanism": "registry"})).status_code == 200
    body = {"outcome": "approved", "data": SOIL, "validUntil": in_days(30)}
    approved = await members.hub.post(f"/access-requests/{request['id']}/decision", body)
    assert approved.json()["status"] == "approved"


@pytest.mark.asyncio
async def test_a_disabled_module_offers_nothing(members, monkeypatch):
    async def supported() -> list[str]:
        return [c["credentialType"] for c in (await members.hub.get("/dcp/metadata")).json()["credentialsSupported"]]

    assert await supported() == ["MembershipCredential", "AccessAuthorizationCredential"]
    monkeypatch.setattr(profile().access_authorization, "enabled", False)
    assert await supported() == ["MembershipCredential"]

    assert (await members.ask()).json()["code"] == "notEnabled"
    assert await members.authorizations(members.provider) == []
    delegation = await members.as_(members.consumer).get("/delegations")
    assert delegation.json() == {"items": [], "total": 0}
    assert (await members.hub.post(f"/delegations/{uuid4()}/revocation")).json()["code"] == "notEnabled"


# ── Delegation ────────────────────────────────────────────────────


class Delegator:
    def __init__(self, members: Members):
        self.members, self.space, self.hub = members, members.space, members.hub
        self.participant, self.delegate = members.consumer, members.third
        self.key = HolderKey()
        self.space.resolver.documents[self.participant.did] = self.key.document(self.participant.did)

    def terms(self, **change) -> dict:
        scope = {"providers": [self.members.provider.did], "data": SOIL, "actions": ["read"]}
        return {"delegateDid": self.delegate.did, "scope": scope, "validUntil": in_days(90), **change}

    def signed(self, terms: dict, key: HolderKey | None = None, **claims) -> dict:
        payload = {"iss": self.participant.did, **terms, **claims}
        return {**terms, "signature": (key or self.key).jws(payload, kid=f"{self.participant.did}#key-1")}

    async def request(self, body: dict):
        return await self.members.as_(self.participant).post("/delegations", body)

    async def issued(self) -> dict:
        requested = await self.request(self.signed(self.terms()))
        assert requested.status_code == 200, requested.text
        decision = f"/delegations/{requested.json()['id']}/decision"
        decided = await self.hub.sign_in(self.space.issuer_user).post(decision, {"outcome": "approved"})
        assert decided.status_code == 200, decided.text
        return decided.json()


@pytest.fixture
def delegator(members, monkeypatch):
    monkeypatch.setattr(profile().delegation, "enabled", True)
    return Delegator(members)


@pytest.mark.asyncio
async def test_a_signed_request_becomes_a_delegation_credential(delegator, db):
    delegation = await delegator.issued()

    assert delegation["status"] == "active"
    credential = await db.get(tables.Credential, UUID(delegation["credentialId"]))
    assert credential.holder_id == delegator.delegate.id
    assert payload_of(credential.jwt)["credentialSubject"] == {
        "id": delegator.delegate.did, "delegator": delegator.participant.did, "providers": [delegator.members.provider.did], "data": SOIL, "actions": ["read"]}
    for side, total in (("delegator", 1), ("delegate", 0)):
        params = {"participantId": str(delegator.participant.id), "side": side}
        assert (await delegator.members.as_(delegator.participant).get("/delegations", params=params)).json()["total"] == total

    path = f"/delegations/{delegation['id']}/revocation"
    assert (await delegator.members.as_(delegator.delegate).post(path)).status_code == 403
    revoked = (await delegator.members.as_(delegator.participant).post(path)).json()
    assert (revoked["status"], revoked["reason"]) == ("revoked", "Revoked by the delegator.")
    held = (await delegator.hub.sign_in(delegator.space.issuer_user).get(f"/credentials/{delegation['credentialId']}")).json()
    assert held["status"] == "revoked" and (await bits(delegator.space, held))["revocation"]


@pytest.mark.asyncio
async def test_only_what_the_delegator_signed_is_delegated(delegator):
    terms = delegator.terms()
    wider = {**terms["scope"], "providers": "any"}

    for body in (
        {**terms, "signature": "signed"},
        delegator.signed(terms, HolderKey()),
        delegator.signed(terms, iss=delegator.delegate.did),
        delegator.signed(terms, scope=wider),
        delegator.signed(terms, scope=None),
        {**delegator.signed(terms), "validUntil": in_days(120)},
    ):
        response = await delegator.request(body)
        assert (response.status_code, response.json()["code"]) == (422, "signature")


@pytest.mark.asyncio
async def test_a_delegation_that_breaks_the_rules_is_refused(delegator):
    scope = delegator.terms()["scope"]
    for change, code in (
        ({"delegateDid": "did:web:nobody.example"}, "delegate"),
        ({"delegateDid": delegator.participant.did}, "delegate"),
        ({"scope": {**scope, "actions": ["transfer"]}}, "scope"),
        ({"scope": {**scope, "data": {"offerings": []}}}, "scope"),
        ({"scope": {**scope, "providers": []}}, "scope"),
        ({"validUntil": in_days(300)}, "validity"),
    ):
        response = await delegator.request(delegator.signed(delegator.terms(**change)))
        assert (response.status_code, response.json()["code"]) == (422, code)


@pytest.mark.asyncio
async def test_a_delegation_ends_with_the_membership_of_either_side(delegator):
    delegation = await delegator.issued()

    await exclude(delegator.space, delegator.delegate)

    [ended] = (await delegator.members.as_(delegator.participant).get("/delegations", params={"status": "revoked"})).json()["items"]
    assert ended["id"] == delegation["id"]
    assert ended["reason"] == "The membership of the delegator or the delegate was suspended or ended."


@pytest.mark.asyncio
async def test_a_refused_delegation_states_the_reason(delegator):
    requested = (await delegator.request(delegator.signed(delegator.terms()))).json()
    path = f"/delegations/{requested['id']}/decision"
    assert (await delegator.hub.post(path, {"outcome": "approved"})).status_code == 403
    delegator.hub.sign_in(delegator.space.issuer_user)

    assert (await delegator.hub.post(path, {"outcome": "rejected"})).json()["code"] == "reasonRequired"
    assert (await delegator.hub.post(path, {"outcome": "rejected", "reason": "Unclear"})).json()["status"] == "rejected"
    assert (await delegator.hub.post(path, {"outcome": "approved"})).json()["code"] == "status"
