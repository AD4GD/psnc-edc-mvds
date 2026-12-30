"""Issued credentials: visibility, status (10.6), renewal (10.4), wallets' requests and the issuer list (9.3)."""
import asyncio
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from api.core.settings import ProjectSettings
from api.v2 import db as tables
from api.v2.app import app as api_v2
from api.v2.clock import now
from api.v2.credentials import status_list
from api.v2.identities import governing_authority
from api.v2.routers import dcp
from api.v2.schemas import RegistryLookupResult
from api.v2.services import issuing
from api.v2.services.providers import get_registry
from sqlalchemy import select, update

from . import seed
from .conftest import ADMISSION, STEERING, user
from .fakes import DID, HolderKey, header_of, in_minutes
from .v2_applications_test import onboarding  # noqa: F401
from .v2_setup_test import space  # noqa: F401


class FakeRegister:
    name = "register"
    automated = True

    def __init__(self, found: bool = True, name: str = "Green Fields Sp. z o.o.", status: str = "active"):
        self.found, self.registered_name, self.status = found, name, status

    def lookup(self, identifier, country) -> RegistryLookupResult:
        return RegistryLookupResult(
            identifier=identifier, country=country, register="KRS", found=self.found,
            registered_name=self.registered_name if self.found else None, status=self.status if self.found else None, checked_at=now(),
        )


@pytest_asyncio.fixture
async def issued(space):  # noqa: F811
    """The active member Green Fields with its credential, and the issuer signed in."""
    app = await space.member()
    active = await space.as_applicant(app).post(f"/applications/{app['id']}/conformance-tests")
    assert active.json()["stage"] == "active"
    space.hub.sign_in(space.issuer_user)
    return app["credentialId"]


async def expiring(db, credential_id: str, days: int) -> None:
    await db.execute(update(tables.Credential).where(tables.Credential.id == UUID(credential_id)).values(valid_until=now() + timedelta(days=days)))
    await db.commit()


async def bits(space, credential: dict) -> dict[str, bool]:  # noqa: F811
    """The credential's bits as a verifier reads them from the public lists."""
    result = {}
    for entry in credential["statusEntries"]:
        path = entry["statusListCredential"].split("/api/v2")[1]
        standard = await space.hub.get(path, headers={"Accept": "application/vc+jwt"})
        connector = await space.hub.get(path, headers={"Accept": "*/*"})
        assert standard.headers["content-type"] == "application/vc+jwt"
        signer = space.signers[credential["issuerDid"]]
        plain, enveloped = signer.verify(standard.text), signer.verify(connector.text)
        assert "vc" not in plain and header_of(standard.text)["typ"] == "vc+jwt"
        assert enveloped["vc"]["credentialSubject"] == plain["credentialSubject"]
        assert enveloped["vc"]["issuer"] == {"id": credential["issuerDid"]}
        assert plain["id"] == entry["statusListCredential"] and plain["credentialSubject"]["statusPurpose"] == entry["purpose"]
        result[entry["purpose"]] = status_list.is_set(status_list.decode(plain["credentialSubject"]["encodedList"]), entry["index"])
    return result


# ── Reading ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_everyone_sees_only_the_credentials_that_concern_them(space, issued, db):  # noqa: F811
    credential = (await space.hub.get(f"/credentials/{issued}")).json()
    assert credential["type"] == "MembershipCredential" and credential["status"] == "valid"
    assert (credential["holderName"], credential["issuerName"]) == ("Green Fields Sp. z o.o.", "PCSS")
    community = await seed.participant(db, "Community")
    await seed.appointment(db, community, "communityRegistration")
    await db.execute(update(tables.Participant).where(tables.Participant.id == UUID(credential["holderId"])).values(member_of_id=community.id))
    await db.commit()

    sees = {
        "authority": ADMISSION,
        "issuer": space.issuer_user,
        "holder": user("participant", participant_id=credential["holderId"]),
        "community": user("community", community_id=str(community.id)),
    }
    for caller in sees.values():
        assert (await space.hub.sign_in(caller).get("/credentials")).json()["total"] == 1
        assert (await space.hub.get(f"/credentials/{issued}")).status_code == 200
    for caller in (user("issuer", issuer_id=str(uuid4())), user("participant", participant_id=str(uuid4())), user("community"), user("applicant")):
        assert (await space.hub.sign_in(caller).get("/credentials")).json() == {"items": [], "total": 0}
        assert (await space.hub.get(f"/credentials/{issued}")).json() == {"code": "notFound", "message": "Credential not found."}


@pytest.mark.asyncio
async def test_credentials_are_filtered(space, issued, db):  # noqa: F811
    async def total(**params) -> int:
        response = await space.hub.get("/credentials", params=params)
        assert response.status_code == 200, response.text
        return response.json()["total"]

    assert await total(q="green") == await total(q=DID) == await total(q=issued[:8]) == 1
    assert await total(q="nobody") == await total(holderId="unknown") == await total(issuerId="unknown") == 0
    assert await total(issuerId=str(space.issuer.id)) == 1 and await total(issuerId="governing-authority") == 0
    assert await total(status=["revoked", "valid"]) == 1 and await total(status="revoked") == 0
    assert await total(type="MembershipCredential") == 1 and await total(renewalDue="true") == 0
    await expiring(db, issued, 20)
    assert await total(renewalDue="true") == 1
    await expiring(db, issued, -1)
    assert await total(renewalDue="true") == await total(status="valid") == 0
    assert await total(status="expired") == 1


# ── Status ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_suspension_and_revocation_reach_the_published_lists(space, issued):  # noqa: F811
    path = f"/credentials/{issued}"
    credential = (await space.hub.get(path)).json()
    assert await bits(space, credential) == {"revocation": False, "suspension": False}

    assert (await space.hub.post(f"{path}/suspension", {"reason": " "})).json()["code"] == "reasonRequired"
    suspended = (await space.hub.post(f"{path}/suspension", {"reason": "Key leaked", "emergency": True})).json()
    assert (suspended["status"], suspended["statusReason"]) == ("suspended", "Emergency suspension: Key leaked")
    assert await bits(space, credential) == {"revocation": False, "suspension": True}
    assert (await space.hub.post(f"{path}/suspension", {"reason": "Again"})).json()["message"] == "Only a valid credential can be suspended."

    reinstated = (await space.hub.post(f"{path}/reinstatement", {"reason": "Key replaced"})).json()
    assert reinstated["status"] == "valid"
    assert await bits(space, credential) == {"revocation": False, "suspension": False}
    assert (await space.hub.post(f"{path}/reinstatement")).json()["message"] == "Only a suspended credential can be reinstated."

    assert (await space.hub.post(f"{path}/revocation")).json()["message"] == "State the reason for the revocation."
    revoked = (await space.hub.post(f"{path}/revocation", {"reason": "Dissolved"})).json()
    assert (revoked["status"], revoked["statusReason"]) == ("revoked", "Dissolved") and revoked["statusChangedAt"]
    assert await bits(space, credential) == {"revocation": True, "suspension": False}
    assert (await space.hub.post(f"{path}/revocation", {"reason": "Again"})).json()["message"] == "The credential is no longer valid."

    lists = (await space.hub.get("/status-lists")).json()
    assert [(item["purpose"], item["size"], item["used"], item["set"]) for item in lists] == [("revocation", 131072, 1, 1), ("suspension", 131072, 1, 0)]
    assert (await space.hub.sign_in(user("participant")).get("/status-lists")).status_code == 403


@pytest.mark.asyncio
async def test_a_suspended_participant_keeps_its_credential_suspended(space, issued, db):  # noqa: F811
    await space.hub.post(f"/credentials/{issued}/suspension", {"reason": "Investigation"})
    participant_id = await db.scalar(select(tables.Participant.id).where(tables.Participant.did == DID))
    measure = {"type": "suspension", "breach": "Key leaked", "emergency": False}
    assert (await space.hub.sign_in(ADMISSION).post(f"/participants/{participant_id}/measures", measure)).status_code == 200

    space.hub.sign_in(space.issuer_user)
    assert (await space.hub.post(f"/credentials/{issued}/reinstatement")).json()["code"] == "participantSuspended"


@pytest.mark.asyncio
async def test_only_the_issuer_of_a_credential_changes_it(space, issued, db):  # noqa: F811
    second = await seed.participant(db, "Second Issuer")
    await seed.appointment(db, second, "issuer")
    other = user("issuer", issuer_id=str(second.id))
    for action in ("revocation", "suspension", "reinstatement", "renewal"):
        path = f"/credentials/{issued}/{action}"
        refused = await space.hub.sign_in(other).post(path, {"reason": "x"})
        assert (refused.status_code, refused.json()["message"][:48]) == (403, "An issuer manages only the credentials it issued")
        assert (await space.hub.sign_in(ADMISSION).post(path, {"reason": "x"})).status_code == 403
        assert (await space.hub.sign_in(space.issuer_user).post(f"/credentials/{uuid4()}/{action}", {"reason": "x"})).status_code == 404


@pytest.mark.asyncio
async def test_simultaneous_issuances_and_revocations_keep_the_lists_correct(space, issued, sessions):  # noqa: F811
    async def issue_one() -> str:
        async with sessions() as session:
            holder = (await session.scalars(select(tables.Participant).where(tables.Participant.did == DID))).one()
            record = await issuing.issue_membership(session, holder)
            await session.commit()
            return str(record.id)

    created = await asyncio.gather(*(issue_one() for _ in range(4)))
    responses = await asyncio.gather(*(space.hub.post(f"/credentials/{c}/revocation", {"reason": "Test"}) for c in created[:3]))
    assert [r.status_code for r in responses] == [200] * 3

    listed = {c: (await space.hub.get(f"/credentials/{c}")).json() for c in [issued, *created]}
    positions = [e["index"] for c in listed.values() for e in c["statusEntries"] if e["purpose"] == "revocation"]
    assert sorted(positions) == [0, 1, 2, 3, 4]
    assert [(await bits(space, listed[c]))["revocation"] for c in [issued, *created]] == [False, True, True, True, False]


@pytest.mark.asyncio
async def test_the_admission_function_manages_the_credentials_of_the_governing_authority(space, db):  # noqa: F811
    own = await issuing.issue_membership(db, await db.get(tables.Participant, space.issuer.id))
    await db.commit()
    await expiring(db, str(own.id), 20)
    path = f"/credentials/{own.id}"

    assert (await space.hub.sign_in(space.issuer_user).post(f"{path}/suspension", {"reason": "x"})).status_code == 403
    assert (await space.hub.sign_in(STEERING).post(f"{path}/suspension", {"reason": "x"})).status_code == 403
    space.hub.sign_in(ADMISSION)
    assert (await space.hub.post(f"{path}/suspension", {"reason": "Key leaked"})).json()["status"] == "suspended"
    assert (await space.hub.post(f"{path}/reinstatement")).json()["status"] == "valid"
    renewed = (await space.hub.post(f"{path}/renewal", {"registerConsulted": True})).json()
    assert (renewed["issuerId"], renewed["replaces"]) == ("governing-authority", str(own.id))
    assert (await space.hub.post(f"{path}/revocation", {"reason": "Replaced"})).json()["status"] == "revoked"


# ── Renewal ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_credential_is_renewed_and_delivered(space, issued, db):  # noqa: F811
    early = await space.hub.post(f"/credentials/{issued}/renewal", {"registerConsulted": True})
    assert (early.status_code, early.json()["code"]) == (409, "notDue")

    chain = [issued]
    for _ in range(3):
        await expiring(db, chain[-1], 20)
        renewed = await space.hub.post(f"/credentials/{chain[-1]}/renewal", {"registerConsulted": True})
        assert renewed.status_code == 200, renewed.text
        assert renewed.json()["replaces"] == chain[-1] and renewed.json()["claims"]["id"] == DID
        chain.append(renewed.json()["id"])

    assert space.wallets.offered[-1].credential_id == chain[-1]
    listed = {c["id"]: c.get("replacedBy") for c in (await space.hub.get("/credentials")).json()["items"]}
    assert listed == dict(zip(chain, [*chain[1:], None]))
    assert (await space.hub.post(f"/credentials/{issued}/renewal", {"registerConsulted": True})).json()["code"] == "notDue"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "register, code",
    [(FakeRegister(found=False), "notFound"), (FakeRegister(status="dissolved"), "notFound"), (FakeRegister(name="Blue Fields"), "dataChanged")],
)
async def test_a_changed_register_entry_prevents_the_renewal(space, issued, db, register, code):  # noqa: F811
    await expiring(db, issued, 20)
    api_v2.dependency_overrides[get_registry] = lambda: register

    response = await space.hub.post(f"/credentials/{issued}/renewal", {"registerConsulted": True})

    assert (response.status_code, response.json()["code"]) == (409, code)


@pytest.mark.asyncio
async def test_without_a_connected_register_the_issuer_states_that_it_consulted_it(space, issued, db):  # noqa: F811
    await expiring(db, issued, 20)

    silent = await space.hub.post(f"/credentials/{issued}/renewal")
    assert (silent.status_code, silent.json()["code"]) == (422, "registerNotConsulted")
    assert (await space.hub.post(f"/credentials/{issued}/renewal", {"registerConsulted": True})).status_code == 200

    lookup = await db.scalar(select(tables.RegistryLookup))
    assert (lookup.provider, lookup.found, lookup.checked_by_user_id) == ("issuer", True, space.issuer_user.user.id)


@pytest.mark.asyncio
async def test_a_failed_conformance_test_prevents_the_renewal(space, issued, db):  # noqa: F811
    await expiring(db, issued, 20)
    space.tester.failing = "catalogueAnswers"

    response = await space.hub.post(f"/credentials/{issued}/renewal", {"registerConsulted": True})

    assert response.json() == {
        "code": "conformance",
        "message": "The conformance test failed, so the credential is not renewed: catalogueAnswers failed. (4.2).",
    }
    holder = await db.scalar(select(tables.Participant.last_conformance).where(tables.Participant.did == DID))
    assert holder["passed"] is False


# ── The wallets' requests ─────────────────────────────────────────


@pytest_asyncio.fixture
async def wallet(space, issued, sessions, monkeypatch):  # noqa: F811
    monkeypatch.setattr(dcp, "DELIVERY_DELAYS", (0, 0))
    api_v2.dependency_overrides[dcp.get_session_factory] = lambda: sessions
    key = HolderKey()
    space.resolver.documents[DID] = key.document()
    return key


def token(key: HolderKey, **change) -> dict:
    claims = {"iss": DID, "sub": DID, "aud": ProjectSettings.issuer_did, "exp": in_minutes(5), **change}
    return {"Authorization": f"Bearer {key.jws(claims)}"}


@pytest.mark.asyncio
async def test_a_wallet_requests_and_receives_its_credential(space, issued, wallet, db):  # noqa: F811
    message = {"type": "CredentialRequestMessage", "holderPid": "request-1", "credentials": [{"id": None}]}

    response = await space.hub.client.post("/api/v2/dcp/credentials", json=message, headers=token(wallet))

    assert response.status_code == 201, response.text
    assert response.text == issued and response.headers["location"].endswith(f"/api/v2/dcp/requests/{issued}")
    [parcel] = space.wallets.stored
    assert (parcel.credential_id, parcel.holder_pid) == (issued, "request-1")
    assert (await space.hub.sign_in(space.issuer_user).get(f"/credentials/{issued}")).json()["delivery"] == "delivered"
    state = await space.hub.get(f"/dcp/requests/{issued}", headers=token(wallet))
    assert (state.json()["status"], state.json()["holderPid"]) == ("ISSUED", "request-1")
    again = await space.hub.client.post("/api/v2/dcp/credentials", json=message, headers=token(wallet))
    assert again.status_code == 404


@pytest.mark.asyncio
async def test_a_wallet_that_refuses_the_delivery_gets_a_new_offer(space, issued, wallet, db):  # noqa: F811
    space.wallets.down = True
    message = {"holderPid": "request-1", "credentials": [{"id": issued}]}
    assert (await space.hub.client.post("/api/v2/dcp/credentials", json=message, headers=token(wallet))).status_code == 201

    credential = await db.get(tables.Credential, UUID(issued), populate_existing=True)
    assert (credential.delivery, credential.holder_pid) == ("pending", None)


@pytest.mark.asyncio
async def test_only_the_holder_can_request_a_credential(space, issued, wallet):  # noqa: F811
    message = {"holderPid": "request-1", "credentials": [{"id": issued}]}
    stranger = "did:web:stranger.example"
    space.resolver.documents[stranger] = wallet.document(stranger)
    refused = [
        {},
        {"Authorization": "Bearer nonsense"},
        token(HolderKey()),
        token(wallet, aud="did:web:other.example"),
        token(wallet, exp=in_minutes(-5)),
        token(wallet, sub="did:web:other.example"),
        token(wallet, iss=stranger, sub=stranger),
    ]
    for headers in refused:
        response = await space.hub.client.post("/api/v2/dcp/credentials", json=message, headers=headers)
        assert (response.status_code, response.json()["code"]) == (401, "unauthenticated")
    assert space.wallets.stored == []


# ── The trusted issuer list ───────────────────────────────────────


@pytest.mark.asyncio
async def test_the_trusted_issuer_list_is_drafted_signed_and_published(space, db):  # noqa: F811
    hub, authority = space.hub, governing_authority().did
    assert (await hub.get("/trusted-issuers/credential")).status_code == 404
    draft = (await hub.sign_in(ADMISSION).get("/trusted-issuers/draft")).json()
    assert draft["basedOnVersion"] == 0
    assert [(i["did"], i["basis"]) for i in draft["issuers"]] == [(authority, "governingAuthority"), (ProjectSettings.issuer_did, "appointment")]
    assert len(draft["changes"]) == 2
    assert (await hub.post("/trusted-issuers/publication")).status_code == 403

    external = {"did": "did:web:lab.example", "name": "Lab", "credentialTypes": ["SoilLabCredential"], "population": "Laboratories",
                "validUntil": (now() + timedelta(days=365)).isoformat()}
    hub.sign_in(STEERING)
    for change, code in (({"did": "lab"}, "invalid"), ({"credentialTypes": []}, "invalid"), ({"credentialTypes": ["MembershipCredential"]}, "coreCredential")):
        response = await hub.post("/trusted-issuers/external", {**external, **change})
        assert (response.status_code, response.json()["code"]) == (422, code)
    draft = (await hub.post("/trusted-issuers/external", external)).json()
    assert draft["changes"][-1] == "Add Lab for SoilLabCredential"
    db.add(tables.BlockedDid(did="did:web:blocked.example", reason="Excluded for fraud", added_at=now()))
    await db.commit()

    published = (await hub.post("/trusted-issuers/publication")).json()
    assert published["version"] == 1 and len(published["issuers"]) == 3
    assert (await hub.post("/trusted-issuers/publication")).json()["code"] == "noChanges"
    signed = await hub.sign_in(None).get("/trusted-issuers/credential")
    assert signed.headers["content-type"] == "application/vc+jwt"
    credential = space.signers[authority].verify(signed.text)
    subject = credential["credentialSubject"]
    assert credential["issuer"] == authority and subject["version"] == 1
    assert [i["credentialTypes"] for i in subject["issuers"]] == [i["credentialTypes"] for i in published["issuers"]]
    assert subject["blockList"] == ["did:web:blocked.example"] and "fraud" not in str(credential)

    entry = next(i for i in published["issuers"] if i["name"] == "Lab")
    draft = (await hub.sign_in(STEERING).client.delete(f"/api/v2/trusted-issuers/external/{entry['id']}")).json()
    assert draft["changes"] == ["Remove Lab for SoilLabCredential"]


@pytest.mark.asyncio
async def test_two_publications_at_once_make_one_version(space):  # noqa: F811
    space.hub.sign_in(STEERING)

    responses = await asyncio.gather(*(space.hub.post("/trusted-issuers/publication") for _ in range(2)))

    assert sorted(r.status_code for r in responses) == [200, 409]
