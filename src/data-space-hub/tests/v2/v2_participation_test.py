"""Participants after their admission: registered data (3.5, 10.4), withdrawal (3.6) and measures (3.7)."""
from datetime import timedelta
from uuid import UUID

import pytest
from api.v2 import db as tables
from api.v2.clock import now
from sqlalchemy import select, update

from . import seed
from .conftest import ADMISSION, STEERING, user
from .fakes import HolderKey
from .v2_applications_test import onboarding  # noqa: F401
from .v2_issued_credentials_test import bits
from .v2_setup_test import claims_for, space  # noqa: F401


def in_days(days: int) -> str:
    return (now() + timedelta(days=days)).isoformat()


async def credentials(space, participant) -> list[dict]:  # noqa: F811
    """The revoked ones last, as their times differ too little to sort by."""
    held = (await space.hub.sign_in(space.issuer_user).get("/credentials", params={"holderId": str(participant.id)})).json()["items"]
    return sorted(held, key=lambda c: c["status"] == "revoked")


async def suspend(space, participant) -> dict:  # noqa: F811
    body = {"type": "suspension", "breach": "The connector is compromised.", "emergency": True}
    response = await space.hub.sign_in(ADMISSION).post(f"/participants/{participant.id}/measures", body)
    assert response.status_code == 200, response.text
    return response.json()


async def exclude(space, participant) -> dict:  # noqa: F811
    space.hub.sign_in(STEERING)
    measure = (await space.hub.post(f"/participants/{participant.id}/measures", {"type": "exclusion", "breach": "Data was resold."})).json()
    await space.as_member(participant).post(f"/measures/{measure['id']}/statements", {"text": "It was not."})
    response = await space.hub.sign_in(STEERING).post(f"/measures/{measure['id']}/decision", {"exclude": True, "reason": "Proven."})
    assert response.status_code == 200, response.text
    return response.json()


async def prove_new_did(space, participant, did: str) -> str:  # noqa: F811
    """The proof for a change to `did`, whose document the resolver serves from now on."""
    key = HolderKey()
    space.resolver.documents[did] = key.document(did)
    challenge = await space.as_member(participant).post(f"/participants/{participant.id}/did-challenge", {"did": did})
    assert challenge.status_code == 200, challenge.text
    return key.jws(claims_for(challenge.json()), kid=f"{did}#key-1")


async def approved_change(space, participant, **changes) -> dict:  # noqa: F811
    if "did" in changes:
        changes["didProof"] = await prove_new_did(space, participant, changes["did"])
    request = await space.as_member(participant).post(f"/participants/{participant.id}/change-requests", changes)
    assert request.status_code == 200, request.text
    decided = await space.hub.sign_in(space.issuer_user).post(f"/change-requests/{request.json()['id']}/decision", {"outcome": "approved"})
    assert decided.status_code == 200, decided.text
    return decided.json()


# ── Reading ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_everyone_sees_only_the_participants_that_concern_them(space, db):  # noqa: F811
    community = await seed.participant(db, "Dairy Initiative")
    await seed.appointment(db, community, "communityRegistration")
    farm = await seed.participant(db, "Small Dairy", member_of=community)
    other = await seed.participant(db, "Other", status="suspended")

    async def names(caller, **params):
        response = await space.hub.sign_in(caller).get("/participants", params=params)
        assert response.status_code == 200, response.text
        return [p["legalName"] for p in response.json()["items"]]

    platform = user("community", community_id=str(community.id))
    assert await names(ADMISSION) == await names(space.issuer_user) == ["Dairy Initiative", "Other", "PCSS", "Small Dairy"]
    assert await names(user("participant", participant_id=str(other.id))) == ["Other"]
    assert await names(platform) == ["Small Dairy"]
    assert await names(user("participant", participant_id=str(community.id))) == ["Dairy Initiative", "Small Dairy"]
    assert await names(user("applicant")) == []
    assert await names(ADMISSION, status=["suspended", "excluded"]) == ["Other"]
    assert await names(ADMISSION, memberOf=str(community.id)) == await names(ADMISSION, q="small") == ["Small Dairy"]

    own = (await space.as_member(farm).get(f"/participants/{farm.id}")).json()
    assert own["memberOf"] == {"participantId": str(community.id), "name": "Dairy Initiative", "did": community.did}
    assert (await space.hub.sign_in(platform).get(f"/participants/{farm.id}")).status_code == 200
    assert (await space.hub.get(f"/participants/{other.id}")).status_code == 403
    assert (await space.as_member(farm).get(f"/participants/{other.id}")).status_code == 403
    assert (await space.hub.sign_in(ADMISSION).get("/participants/unknown")).status_code == 404


@pytest.mark.asyncio
async def test_an_applicant_becomes_a_participant_with_its_activation(space, db):  # noqa: F811
    p = await seed.participant(db, "Green Fields", status="onboarding")
    space.hub.sign_in(user("applicant", participant_id=str(p.id)))
    assert (await space.hub.get("/session")).json()["roles"] == ["applicant"]

    await db.execute(update(tables.Participant).where(tables.Participant.id == p.id).values(status="active"))
    await db.commit()

    assert (await space.hub.get("/session")).json()["roles"] == ["participant"]


@pytest.mark.asyncio
async def test_a_community_acts_as_one_only_while_it_is_appointed(space, db):  # noqa: F811
    community = await seed.participant(db, "Dairy Initiative")
    appointment = await seed.appointment(db, community, "communityRegistration")
    space.as_member(community)
    acting = (await space.hub.get("/session")).json()
    assert (acting["roles"], acting["communityId"]) == (["participant", "community"], str(community.id))

    await db.execute(update(tables.Appointment).where(tables.Appointment.id == appointment.id).values(status="ended"))
    await db.commit()

    assert (await space.hub.get("/session")).json()["roles"] == ["participant"]
    assert (await space.hub.sign_in(user("community", community_id=str(community.id))).get("/session")).json()["roles"] == []


@pytest.mark.asyncio
async def test_a_community_acts_for_its_members_until_they_leave_even_after_its_appointment(space, db):  # noqa: F811
    community = await seed.participant(db, "Dairy Initiative")
    farm = await seed.member(db, "Small Dairy", member_of=community)
    other = await seed.participant(db, "Other")
    platform = user("community", community_id=str(community.id))
    contact = {"name": "Jan", "email": "jan@farm.example"}
    incident = {"category": "other", "description": "Phishing", "awareSince": in_days(0), "affectsOthers": False}

    assert (await space.hub.sign_in(platform).get("/session")).json()["roles"] == ["community"]
    assert (await space.hub.patch(f"/participants/{farm.id}/contact", contact)).json()["contact"] == contact
    assert (await space.hub.patch(f"/participants/{other.id}/contact", contact)).status_code == 403
    assert (await space.hub.post("/incidents", {**incident, "participantId": str(farm.id)})).json()["participantName"] == "Small Dairy"
    assert (await space.hub.post("/incidents", {**incident, "participantId": str(other.id)})).status_code == 403
    assert (await space.hub.get("/incidents")).json()["total"] == 1
    change = await space.hub.post(f"/participants/{farm.id}/change-requests", {"legalName": "Smaller Dairy"})
    assert change.status_code == 200 and (await space.hub.get("/change-requests")).json()["total"] == 1
    assert (await space.hub.delete(f"/change-requests/{change.json()['id']}")).status_code == 204

    measure = await suspend(space, farm)
    space.hub.sign_in(platform)
    assert (await space.hub.get("/measures")).json()["total"] == 1
    assert (await space.hub.post(f"/measures/{measure['id']}/appeal", {"grounds": "The key was rotated."})).json()["appeal"]["filedAt"]
    assert (await space.hub.post(f"/participants/{farm.id}/withdrawal", {"effectiveAt": in_days(40)})).json()["status"] == "withdrawing"

    await db.execute(update(tables.Participant).where(tables.Participant.id == farm.id).values(status="withdrawn"))
    await db.commit()
    assert (await space.hub.get("/session")).json()["roles"] == []


# ── Contact, connector and conformance ────────────────────────────


@pytest.mark.asyncio
async def test_a_participant_changes_its_contact_and_its_endpoints(space, db):  # noqa: F811
    p, host = await seed.participant(db, "Green Fields"), await seed.participant(db, "Host")
    space.as_member(p)
    contact = {"name": "Jan", "email": "jan@green.example"}
    endpoints = {"dspEndpoint": "https://new.example/dsp", "credentialService": "https://new.example/wallet"}

    assert (await space.hub.patch(f"/participants/{p.id}/contact", contact)).json()["contact"] == contact
    assert (await space.hub.patch(f"/participants/{p.id}/contact", {"name": "Jan", "email": "jan"})).status_code == 422
    assert (await space.hub.put(f"/participants/{p.id}/connector", endpoints)).json()["connector"] == endpoints
    assert (await space.hub.put(f"/participants/{p.id}/connector", {**endpoints, "dspEndpoint": "http://new.example"})).status_code == 422
    assert (await space.hub.put(f"/participants/{host.id}/connector", endpoints)).status_code == 403

    await db.execute(update(tables.Participant).where(tables.Participant.id == p.id).values(hosting_provider_id=host.id))
    await db.commit()
    assert (await space.hub.put(f"/participants/{p.id}/connector", endpoints)).json()["code"] == "hosted"


@pytest.mark.asyncio
async def test_a_participant_repeats_the_conformance_test(space, db):  # noqa: F811
    p = await seed.participant(db, "Green Fields")
    path = f"/participants/{p.id}/conformance-tests"
    space.tester.failing = "walletPresents"

    result = (await space.as_member(p).post(path)).json()

    assert result["passed"] is False
    shown = (await space.hub.get(f"/participants/{p.id}")).json()
    assert shown["lastConformance"] == result and shown["status"] == "active"
    space.tester.down = True
    assert (await space.hub.post(path)).json()["code"] == "conformanceUnavailable"
    assert (await space.hub.sign_in(ADMISSION).post(path)).status_code == 403


# ── Changes of registered data ────────────────────────────────────


@pytest.mark.asyncio
async def test_a_changed_name_is_issued_in_a_new_credential(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    [old] = await credentials(space, p)

    decided = await approved_change(space, p, legalName="Greener Fields", country="PL")

    assert decided["changes"] == {"legalName": "Greener Fields"} and decided["previous"] == {"legalName": "Green Fields"}
    new, replaced = await credentials(space, p)
    assert (new["id"], new["status"], new["claims"]["legalName"]) == (decided["newCredentialId"], "valid", "Greener Fields")
    assert (replaced["id"], replaced["status"]) == (old["id"], "revoked")
    assert await bits(space, replaced) == {"revocation": True, "suspension": False}
    assert await bits(space, new) == {"revocation": False, "suspension": False}
    assert [parcel.credential_id for parcel in space.wallets.offered] == [new["id"]]


@pytest.mark.asyncio
async def test_a_changed_did_is_resolved_first_and_named_in_every_new_credential(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    new_did = "did:web:new.example"
    proof = await prove_new_did(space, p, new_did)
    request = (await space.hub.post(f"/participants/{p.id}/change-requests", {"did": new_did, "didProof": proof})).json()
    assert request["changes"] == {"did": new_did}
    document = space.resolver.documents.pop(new_did)
    decision = f"/change-requests/{request['id']}/decision"
    space.hub.sign_in(space.issuer_user)
    assert (await space.hub.post(decision, {"outcome": "approved"})).json()["code"] == "didUnresolved"
    assert (await space.hub.get(f"/participants/{p.id}")).json()["did"] == p.did

    space.resolver.documents[new_did] = document
    assert (await space.hub.post(decision, {"outcome": "approved"})).status_code == 200

    new, old = await credentials(space, p)
    assert (new["claims"]["id"], new["holderDid"], old["status"]) == (new_did, new_did, "revoked")
    assert (await space.hub.get(f"/participants/{p.id}")).json()["did"] == new_did


@pytest.mark.asyncio
async def test_a_new_did_needs_proof_that_the_participant_controls_it(space, db):  # noqa: F811
    p, new_did = await seed.member(db, "Green Fields"), "did:web:new.example"
    path = f"/participants/{p.id}/change-requests"
    proof = await prove_new_did(space, p, new_did)

    async def code(did: str, jws) -> str:
        return (await space.hub.post(path, {"did": did, "didProof": jws})).json()["code"]

    assert await code(new_did, None) == "didProof"
    assert await code("did:web:other.example", proof) == "noChallenge"
    stranger = HolderKey().jws({}, kid=f"{new_did}#key-1")
    assert await code(new_did, stranger) == "invalidProof"
    assert (await space.hub.post(path, {"did": new_did, "didProof": proof})).status_code == 200
    stored = await db.scalar(select(tables.ChangeRequest.did_proof))
    assert stored == proof and await db.scalar(select(tables.DidChangeChallenge)) is None
    assert (await space.hub.post(f"/participants/{p.id}/did-challenge", {"did": "did:key:z6Mk"})).json()["code"] == "didMethod"
    stranger = space.hub.sign_in(user("participant", participant_id=str(space.issuer.id)))
    assert (await stranger.post(f"/participants/{p.id}/did-challenge", {"did": new_did})).status_code == 403


@pytest.mark.asyncio
async def test_a_change_of_a_suspended_participant_is_issued_suspended(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    measure = await suspend(space, p)
    await approved_change(space, p, legalName="Greener Fields")

    new, old = await credentials(space, p)
    assert (new["status"], old["status"]) == ("suspended", "revoked")
    assert (await space.hub.sign_in(ADMISSION).post(f"/measures/{measure['id']}/lift", {"reason": "Fixed."})).status_code == 200
    new, old = await credentials(space, p)
    assert (new["status"], old["status"]) == ("valid", "revoked")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "changes, status, code",
    [
        ({"legalName": "Green Fields"}, 422, "noChange"),
        ({"country": "Poland"}, 422, "invalid"),
        ({"did": "did:key:z6Mk"}, 422, "didMethod"),
        ({"did": "did:web:pcss.example"}, 409, "didTaken"),
    ],
)
async def test_a_change_that_breaks_the_rules_is_refused(space, db, changes, status, code):  # noqa: F811
    p = await seed.participant(db, "Green Fields")
    await seed.participant(db, "Other", did="did:web:pcss.example")

    response = await space.as_member(p).post(f"/participants/{p.id}/change-requests", changes)

    assert (response.status_code, response.json()["code"]) == (status, code)


@pytest.mark.asyncio
async def test_a_pending_change_can_be_withdrawn_and_a_rejected_one_states_why(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    path = f"/participants/{p.id}/change-requests"
    first = (await space.as_member(p).post(path, {"legalName": "One"})).json()
    assert (await space.hub.post(path, {"legalName": "Two"})).json()["code"] == "pending"
    assert (await space.hub.delete(f"/change-requests/{first['id']}")).status_code == 204
    second = (await space.hub.post(path, {"legalName": "Two"})).json()

    space.hub.sign_in(space.issuer_user)
    decision = f"/change-requests/{second['id']}/decision"
    assert (await space.hub.post(decision, {"outcome": "rejected"})).json()["code"] == "reasonRequired"
    assert (await space.hub.post(decision, {"outcome": "rejected", "reason": "Not in the register."})).json()["status"] == "rejected"
    assert (await space.hub.post(decision, {"outcome": "approved"})).json()["code"] == "decided"
    space.as_member(p)
    assert (await space.hub.delete(f"/change-requests/{second['id']}")).json()["code"] == "decided"
    listed = (await space.hub.get("/change-requests", params={"status": "rejected"})).json()
    assert [c["reason"] for c in listed["items"]] == ["Not in the register."]
    stranger = user("participant", participant_id=str(space.issuer.id))
    assert (await space.hub.sign_in(stranger).get("/change-requests")).json()["total"] == 0


# ── Withdrawal ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_withdrawal_takes_effect_after_its_notice(space, sessions, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    await seed.appointment(db, p, "hostingProvider")
    path = f"/participants/{p.id}/withdrawal"
    assert (await space.as_member(p).post(path, {"effectiveAt": in_days(10)})).json()["code"] == "notice"
    leaving = (await space.hub.post(path, {"effectiveAt": in_days(30), "reason": "Closing down"})).json()
    assert (leaving["status"], leaving["withdrawal"]["reason"]) == ("withdrawing", "Closing down")

    await space.maintain(sessions)
    assert (await space.as_member(p).get(f"/participants/{p.id}")).json()["status"] == "withdrawing"
    await db.execute(update(tables.Participant).where(tables.Participant.id == p.id).values(withdrawal_effective_at=now()))
    await db.commit()
    assert (await space.hub.delete(path)).json()["code"] == "status"
    await space.maintain(sessions)

    left = (await space.hub.get(f"/participants/{p.id}")).json()
    assert left["status"] == "withdrawn" and "listedSince" not in left
    assert [a["status"] for a in left["appointments"]] == ["ended"]
    [credential] = await credentials(space, p)
    assert (credential["status"], credential["statusReason"]) == ("revoked", "Withdrawal of the participant (3.6).")
    assert await bits(space, credential) == {"revocation": True, "suspension": False}


@pytest.mark.asyncio
async def test_a_cancelled_withdrawal_leaves_a_suspension_in_place(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    path = f"/participants/{p.id}/withdrawal"
    await space.as_member(p).post(path, {"effectiveAt": in_days(40)})
    assert (await space.hub.delete(path)).json()["status"] == "active"

    await suspend(space, p)
    await space.as_member(p).post(path, {"effectiveAt": in_days(40)})
    kept = (await space.hub.delete(path)).json()

    assert kept["status"] == "suspended" and "withdrawal" not in kept
    assert (await space.hub.delete(path)).json()["code"] == "status"


@pytest.mark.asyncio
async def test_an_organisation_that_left_can_be_admitted_again_with_its_did(space, db):  # noqa: F811
    await seed.participant(db, "Former", did="did:web:former.example", status="withdrawn")

    app = await space.member(did="did:web:former.example")

    assert app["stage"] == "testing"


# ── Measures ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_warning_sets_a_remedy_period(space, db):  # noqa: F811
    p = await seed.participant(db, "Green Fields")
    path = f"/participants/{p.id}/measures"
    warning = {"type": "warning", "breach": "Offerings without a licence.", "remedyUntil": in_days(14)}

    assert (await space.hub.sign_in(STEERING).post(path, warning)).json()["code"] == "wrongFunction"
    space.hub.sign_in(ADMISSION)
    assert (await space.hub.post(path, {**warning, "remedyUntil": in_days(13)})).json()["code"] == "remedyPeriod"
    measure = (await space.hub.post(path, warning)).json()
    assert (measure["state"], measure["createdBy"]) == ("open", "Admission function")
    assert (await space.hub.post(path, warning)).json() == {"code": "duplicate", "message": "A warning is already in effect."}

    said = (await space.as_member(p).post(f"/measures/{measure['id']}/statements", {"text": "We are adding it."})).json()
    assert [(s["by"], s["text"]) for s in said["statements"]] == [("participant", "We are adding it.")]
    assert (await space.hub.post(f"/measures/{measure['id']}/appeal", {"grounds": "No"})).json()["code"] == "notAppealable"
    closed = (await space.hub.sign_in(ADMISSION).post(f"/measures/{measure['id']}/close", {"outcome": "remedied"})).json()
    assert (closed["state"], closed["outcome"]) == ("remedied", "Remedied.")
    assert (await space.as_member(p).post(f"/measures/{measure['id']}/statements", {"text": "Thanks"})).json()["code"] == "closed"


@pytest.mark.asyncio
async def test_a_suspension_reaches_the_credentials_and_an_upheld_appeal_lifts_it(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    measure = await suspend(space, p)
    [credential] = await credentials(space, p)
    assert (credential["status"], (await space.hub.get(f"/participants/{p.id}")).json()["status"]) == ("suspended", "suspended")
    assert await bits(space, credential) == {"revocation": False, "suspension": True}

    appeal = f"/measures/{measure['id']}/appeal"
    assert (await space.as_member(space.issuer).post(appeal, {"grounds": "Mine"})).status_code == 403
    assert (await space.as_member(p).post(appeal, {"grounds": "It was a test."})).status_code == 200
    assert (await space.hub.post(appeal, {"grounds": "Again"})).json()["code"] == "duplicate"
    pending = (await space.hub.sign_in(STEERING).get("/measures", params={"appealPending": True})).json()
    assert [m["id"] for m in pending["items"]] == [measure["id"]]
    assert (await space.hub.sign_in(ADMISSION).post(f"{appeal}/decision", {"outcome": "upheld", "reason": "Yes"})).status_code == 403
    decided = (await space.hub.sign_in(STEERING).post(f"{appeal}/decision", {"outcome": "upheld", "reason": "It was a test."})).json()

    assert (decided["state"], decided["outcome"], decided["appeal"]["outcome"]) == ("lifted", "Lifted on appeal: It was a test.", "upheld")
    [credential] = await credentials(space, p)
    assert credential["status"] == "valid"
    assert await bits(space, credential) == {"revocation": False, "suspension": False}


@pytest.mark.asyncio
async def test_lifting_a_suspension_leaves_what_the_issuer_suspended(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    [credential] = await credentials(space, p)
    await space.hub.post(f"/credentials/{credential['id']}/suspension", {"reason": "Key leaked"})
    measure = await suspend(space, p)

    lifted = await space.hub.sign_in(ADMISSION).post(f"/measures/{measure['id']}/lift", {"reason": "Fixed."})

    assert lifted.json()["state"] == "lifted"
    [credential] = await credentials(space, p)
    assert (credential["status"], credential["statusReason"]) == ("suspended", "Key leaked")


@pytest.mark.asyncio
async def test_an_exclusion_is_decided_only_after_the_participant_was_heard(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    path = f"/participants/{p.id}/measures"
    assert (await space.hub.sign_in(ADMISSION).post(path, {"type": "exclusion", "breach": "Resale"})).json()["code"] == "wrongFunction"
    measure = (await space.hub.sign_in(STEERING).post(path, {"type": "exclusion", "breach": "Resale"})).json()
    decision = f"/measures/{measure['id']}/decision"
    assert measure["state"] == "hearing"
    assert (await space.hub.post(decision, {"exclude": True, "reason": "Proven"})).json()["code"] == "notHeard"

    await db.execute(update(tables.Measure).values(created_at=now() - timedelta(days=14)))
    await db.commit()
    assert (await space.hub.post(decision, {"exclude": True, "reason": "Proven"})).json()["code"] == "notHeard"
    await db.execute(update(tables.Measure).values(notified_at=now() - timedelta(days=14)))
    await db.commit()
    spared = (await space.hub.post(decision, {"exclude": False, "reason": "Not proven"})).json()

    assert (spared["state"], (await space.hub.get(f"/participants/{p.id}")).json()["status"]) == ("notExcluded", "active")


@pytest.mark.asyncio
async def test_an_exclusion_ends_the_membership_and_an_upheld_appeal_restores_it_with_a_new_credential(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    await suspend(space, p)
    measure = await exclude(space, p)
    [old] = await credentials(space, p)
    assert (old["status"], (await space.hub.get(f"/participants/{p.id}")).json()["status"]) == ("revoked", "excluded")
    assert await bits(space, old) == {"revocation": True, "suspension": False}
    states = {m["type"]: m["state"] for m in (await space.as_member(p).get("/measures")).json()["items"]}
    assert states == {"suspension": "lifted", "exclusion": "excluded"}

    appeal = f"/measures/{measure['id']}/appeal"
    assert (await space.hub.post(appeal, {"grounds": "The evidence was forged."})).status_code == 200
    decided = (await space.hub.sign_in(STEERING).post(f"{appeal}/decision", {"outcome": "upheld", "reason": "Forged."})).json()

    assert decided["state"] == "excluded" and decided["outcome"] == "Exclusion reversed on appeal: Forged."
    restored = (await space.hub.get(f"/participants/{p.id}")).json()
    assert restored["status"] == "active" and restored["listedSince"]
    new, revoked = await credentials(space, p)
    assert (new["status"], revoked["id"], revoked["status"]) == ("valid", old["id"], "revoked")
    assert [parcel.credential_id for parcel in space.wallets.offered] == [new["id"]]


@pytest.mark.asyncio
async def test_a_late_appeal_is_refused(space, db):  # noqa: F811
    p = await seed.member(db, "Green Fields")
    measure = await suspend(space, p)
    await db.execute(update(tables.Measure).values(appeal_due_by=now() - timedelta(days=1)))
    await db.commit()

    response = await space.as_member(p).post(f"/measures/{measure['id']}/appeal", {"grounds": "Late"})

    assert (response.status_code, response.json()["code"]) == (409, "late")


@pytest.mark.asyncio
async def test_measures_are_private_to_the_participant_and_the_authority(space, db):  # noqa: F811
    p, other = await seed.member(db, "Green Fields"), await seed.participant(db, "Other")
    measure = await suspend(space, p)

    assert (await space.as_member(other).get("/measures")).json()["total"] == 0
    assert (await space.hub.get(f"/measures/{measure['id']}")).status_code == 403
    assert (await space.hub.get("/measures/unknown")).status_code == 404
    space.hub.sign_in(ADMISSION)
    for params, total in (({"open": True}, 1), ({"open": False}, 0), ({"type": "warning"}, 0), ({"participantId": str(p.id)}, 1), ({"appealed": True}, 0)):
        assert (await space.hub.get("/measures", params=params)).json()["total"] == total


# ── Incidents ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_an_incident_is_closed_with_a_written_report(space, db):  # noqa: F811
    p, other = await seed.participant(db, "Green Fields"), await seed.participant(db, "Other")
    body = {"category": "keyCompromise", "description": "A laptop was stolen.", "awareSince": in_days(-1), "affectsOthers": False}
    assert (await space.as_member(p).post("/incidents", {**body, "description": " "})).status_code == 422
    incident = (await space.hub.post("/incidents", body)).json()
    assert (incident["status"], incident["participantName"]) == ("reported", "Green Fields")
    assert (await space.as_member(other).get("/incidents")).json()["total"] == 0

    path = f"/incidents/{incident['id']}/closure"
    assert (await space.as_member(p).post(path, {"report": "Done"})).status_code == 403
    assert (await space.hub.sign_in(ADMISSION).post(path, {"report": ""})).status_code == 422
    assert (await space.hub.post(path, {"report": "The key was replaced."})).json()["status"] == "closed"
    assert (await space.hub.post(path, {"report": "Again"})).json()["code"] == "closed"
    assert (await space.hub.get("/incidents", params={"status": "closed"})).json()["total"] == 1
    assert await db.scalar(select(tables.Incident.closed_by_user_id).where(tables.Incident.id == UUID(incident["id"]))) == ADMISSION.user.id
