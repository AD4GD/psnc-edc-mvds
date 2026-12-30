"""Members that a community registers through its own platform (3.4, P26)."""
from uuid import UUID

import pytest
import pytest_asyncio
from api.v2 import db as tables
from api.v2.clock import now
from sqlalchemy import update

from . import seed
from .conftest import ADMISSION, user
from .fakes import DID, HolderKey, payload_of
from .v2_applications_test import onboarding  # noqa: F401
from .v2_setup_test import DSP, WALLET, claims_for, space  # noqa: F401

OWN = {"mode": "own", "did": DID, "dspEndpoint": DSP, "credentialService": WALLET}


class Community:
    def __init__(self, space, participant, appointment):  # noqa: F811
        self.space, self.hub, self.participant, self.appointment = space, space.hub, participant, appointment
        self.path = f"/communities/{participant.id}"

    def sign_in(self):
        return self.hub.sign_in(user("community", community_id=str(self.participant.id)))

    def registration(self, **change) -> dict:
        checked = now().isoformat()
        return {
            "applicant": {
                "entityType": "naturalPerson",
                "legalName": "Jan Kowalski",
                "legalIdentifier": {"type": "nationalRegister", "value": "PL-0001"},
                "country": "PL",
                "contact": {"name": "Jan Kowalski", "email": "jan@farm.example"},
                "publicAdministration": False,
            },
            "agreement": {"version": "0.2-draft", "signedAt": checked, "signedBy": "Jan Kowalski", "acceptanceRecord": "record 17"},
            "confirmedChecks": [{"id": i, "evidence": f"{i} seen", "checkedAt": checked} for i in ("existence", "authorisation", "agreement")],
            "setup": OWN,
            **change,
        }

    async def register(self, **change):
        return await self.sign_in().post(f"{self.path}/registrations", self.registration(**change))

    async def admitted(self, **change) -> str:
        """The id of a registration that the governing authority approved."""
        registered = await self.register(**change)
        assert registered.status_code == 200, registered.text
        registration_id = registered.json()["registrationId"]
        decision = await self.hub.sign_in(ADMISSION).post(f"/applications/{registration_id}/decision", {"outcome": "approved"})
        assert decision.status_code == 200, decision.text
        return registration_id

    async def state(self, registration_id: str) -> dict:
        return (await self.sign_in().get(f"{self.path}/registrations/{registration_id}")).json()

    async def active_member(self) -> dict:
        registration_id = await self.admitted()
        assert (await self.sign_in().post(f"/applications/{registration_id}/conformance-tests")).json()["stage"] == "active"
        [member] = (await self.hub.get(f"{self.path}/members")).json()["items"]
        return member


async def appoint(db, space, *repeated: str) -> Community:  # noqa: F811
    participant = await seed.participant(db, "Dairy Initiative")
    scope = {"population": "Dairy farmers", "repeatedChecks": list(repeated)}
    return Community(space, participant, await seed.appointment(db, participant, "communityRegistration", scope=scope))


@pytest_asyncio.fixture
async def community(space, db):  # noqa: F811
    return await appoint(db, space)


@pytest.mark.asyncio
async def test_a_registered_member_receives_its_credential_with_the_admission(community, db):
    registered = (await community.register()).json()
    assert registered["stage"] == "decision"
    app = (await community.hub.get(f"/applications/{registered['registrationId']}")).json()
    assert app["source"]["communityName"] == "Dairy Initiative"
    assert [(c["id"], c["status"], c["confirmedBy"]) for c in app["checks"][:3]] == [
        (i, "passed", "community") for i in ("existence", "authorisation", "agreement")]

    decision = f"/applications/{registered['registrationId']}/decision"
    decided = (await community.hub.sign_in(ADMISSION).post(decision, {"outcome": "approved"})).json()

    assert decided["stage"] == "testing"
    control = decided["checks"][3]
    assert (control["status"], control["confirmedBy"], control["evidence"][0]["kind"]) == ("passed", "community", "communityConfirmation")
    state = await community.state(registered["registrationId"])
    assert (state["stage"], state["did"]) == ("testing", DID)
    subject = payload_of((await db.get(tables.Credential, UUID(state["credentialId"]))).jwt)["credentialSubject"]
    assert (subject["legalName"], subject["memberOf"]) == ("Jan Kowalski", community.participant.did)


@pytest.mark.asyncio
async def test_the_community_sees_its_members_and_reports_a_departure(community):
    member = await community.active_member()
    assert (member["name"], member["participantStatus"], member["credentialStatus"], member["hosted"]) == ("Jan Kowalski", "active", "valid", False)
    counts = {"registered": 1, "activeParticipants": 1, "naturalPersons": 1, "onboarding": 0}
    assert (await community.hub.get(f"{community.path}/summary")).json() == counts

    departure = f"{community.path}/members/{member['participantId']}/departure"
    left = (await community.hub.post(departure, {"reason": "Sold the farm"})).json()

    assert (left["participantStatus"], left["credentialStatus"]) == ("withdrawn", "revoked")
    assert (await community.hub.post(departure)).json()["code"] == "status"
    other = f"{community.path}/members/{community.space.issuer.id}/departure"
    assert (await community.hub.post(other)).status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change, status, code",
    [
        ({"confirmedChecks": []}, 422, "checks"),
        ({"agreement": {"version": "0.2-draft", "signedAt": "2026-12-01T10:00:00Z", "signedBy": "Jan", "acceptanceRecord": " "}}, 422, "acceptance"),
        ({"agreement": {"version": "0.1", "signedAt": "2026-12-01T10:00:00Z", "signedBy": "Jan", "acceptanceRecord": "17"}}, 409, "version"),
        ({"setup": {**OWN, "did": "did:key:z6Mk"}}, 422, "didMethod"),
        ({"setup": {"mode": "hosted", "hostingProviderId": "nobody"}}, 422, "hostingProvider"),
    ],
)
async def test_a_registration_that_breaks_the_rules_is_refused(community, change, status, code):
    response = await community.register(**change)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert (await community.hub.get(f"{community.path}/members")).json()["total"] == 0


@pytest.mark.asyncio
async def test_a_public_administration_needs_evidence_of_substantial_assurance(community, db):
    applicant = {**community.registration()["applicant"], "entityType": "legalEntity", "publicAdministration": True}
    confirmed = community.registration()["confirmedChecks"]
    assert (await community.register(applicant=applicant)).json()["code"] == "assurance"
    misplaced = [{**confirmed[0], "substantialEvidence": "registerAuthority"}, *confirmed[1:]]
    assert (await community.register(applicant=applicant, confirmedChecks=misplaced)).json()["code"] == "substantialEvidence"

    stated = [confirmed[0], {**confirmed[1], "substantialEvidence": "registerAuthority"}, confirmed[2]]
    app = await community.space.onboarding.application({"id": await community.admitted(applicant=applicant, confirmedChecks=stated)})

    participant = await db.get(tables.Participant, UUID(app["participantId"]))
    assert participant.assurance_level == "substantial"


@pytest.mark.asyncio
async def test_the_issuer_repeats_the_checks_named_in_the_appointment(space, db):  # noqa: F811
    community = await appoint(db, space, "existence")
    registered = (await community.register()).json()
    assert registered["stage"] == "verification"

    app = await space.onboarding.application({"id": registered["registrationId"]})
    assert [(c["status"], c.get("repeatedByIssuer")) for c in app["checks"][:3]] == [("pending", True), ("passed", None), ("passed", None)]
    assert (await space.onboarding.check({"id": registered["registrationId"]}, "existence")).json()["stage"] == "decision"


@pytest.mark.asyncio
async def test_the_member_proves_its_did_when_the_issuer_repeats_that_check(space, db):  # noqa: F811
    community = await appoint(db, space, "didControl")
    registration_id = await community.admitted()
    assert (await community.state(registration_id))["stage"] == "setup"

    key = HolderKey()
    space.resolver.documents[DID] = key.document()
    challenge = (await community.sign_in().post(f"/applications/{registration_id}/did-challenge")).json()
    proven = await community.hub.post(f"/applications/{registration_id}/did-proof", {"jws": key.jws(claims_for(challenge))})

    assert proven.json()["stage"] == "testing"
    assert proven.json()["checks"][3]["confirmedBy"] == "issuer"


@pytest.mark.asyncio
async def test_a_hosted_member_is_set_up_once_the_hosting_answers(community, sessions, db):
    host = await seed.participant(db, "Host")
    await seed.appointment(db, host, "hostingProvider")
    community.space.hosting.down = True
    registration_id = await community.admitted(setup={"mode": "hosted", "hostingProviderId": str(host.id)})
    waiting = await community.space.onboarding.application({"id": registration_id})
    assert (waiting["stage"], waiting["setup"]["provisioning"]) == ("setup", "requested")

    community.space.hosting.down = False
    await community.space.maintain(sessions)

    ready = await community.space.onboarding.application({"id": registration_id})
    assert (ready["stage"], ready["setup"]["provisioning"]) == ("testing", "ready")
    [parcel] = community.space.wallets.stored
    assert parcel.credential_id == ready["credentialId"] and parcel.hosted


@pytest.mark.asyncio
async def test_the_interface_exists_only_for_an_appointed_community(community, db):
    info = (await community.sign_in().get(f"{community.path}/interface")).json()
    assert info["endpoint"].endswith(f"/api/v2{community.path}/registrations")
    assert (info["clientId"], info["population"], info["repeatedChecks"]) == ("community-dairy-initiative", "Dairy farmers", [])

    other = user("community", community_id=str(community.space.issuer.id))
    assert (await community.hub.sign_in(other).get(f"{community.path}/interface")).status_code == 403
    assert (await community.hub.post(f"{community.path}/registrations", community.registration())).status_code == 403
    assert (await community.hub.sign_in(ADMISSION).get(f"{community.path}/interface")).status_code == 200
    assert (await community.hub.post(f"{community.path}/registrations", community.registration())).status_code == 403

    await db.execute(update(tables.Appointment).where(tables.Appointment.id == community.appointment.id).values(status="suspended"))
    await db.commit()
    assert (await community.register()).status_code == 403
    assert (await community.hub.sign_in(ADMISSION).get(f"{community.path}/interface")).json()["code"] == "notAppointed"
