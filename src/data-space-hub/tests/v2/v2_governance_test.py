"""Appointments (1.3), the block list and recognised data spaces (7), the report (5.3) and the worklist."""
import pytest
from api.v2 import db as tables
from api.v2.clock import now
from sqlalchemy import select, update

from . import seed
from .conftest import ADMISSION, STEERING, user
from .fakes import DID, payload_of
from .v2_applications_test import onboarding  # noqa: F401
from .v2_participation_test import exclude, in_days, suspend
from .v2_setup_test import space  # noqa: F401

MET = {"checksEquivalent": True, "standardVersions": True, "didMethods": True, "conformanceTestedWith": "PCSS"}


def appointment(participant, role: str = "sharedServiceOperator", **change) -> dict:
    return {
        "participantId": str(participant.id),
        "role": role,
        "scope": {"service": "Catalogue"},
        "validUntil": in_days(700),
        "baselineVerified": True,
        "roleRequirementsVerified": True,
        **change,
    }


async def assured(db, name: str, level: str = "substantial"):
    p = await seed.participant(db, name)
    await db.execute(update(tables.Participant).where(tables.Participant.id == p.id).values(assurance_level=level))
    await db.commit()
    return p


# ── Appointments ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_participant_is_appointed_reviewed_and_gives_the_role_up(space, db):  # noqa: F811
    p = await assured(db, "Operator")
    created = await space.hub.sign_in(STEERING).post("/appointments", appointment(p))
    assert created.status_code == 200, created.text
    appointed = created.json()
    assert (appointed["status"], appointed["organisationName"], appointed["scope"]) == ("active", "Operator", {"service": "Catalogue"})

    path = f"/appointments/{appointed['id']}"
    reviewed = (await space.hub.post(f"{path}/review", {"note": "All in order."})).json()
    assert reviewed["lastReviewedAt"] and reviewed["nextReviewAt"] > appointed["nextReviewAt"]
    assert (await space.hub.post(f"{path}/end", {"status": "suspended"})).json()["code"] == "reasonRequired"
    assert (await space.hub.post(f"{path}/end", {"status": "suspended", "reason": "Outages"})).json()["status"] == "suspended"
    assert (await space.as_member(space.issuer).post(f"{path}/relinquishment")).status_code == 403
    ended = (await space.as_member(p).post(f"{path}/relinquishment", {"reason": "No capacity"})).json()
    assert (ended["status"], ended["statusReason"]) == ("ended", "Relinquished by the holder: No capacity")
    assert (await space.hub.post(f"{path}/relinquishment")).json()["code"] == "ended"
    assert (await space.hub.get("/appointments")).json()["total"] == 1
    assert (await space.hub.sign_in(ADMISSION).get("/appointments", params={"status": "active"})).json()["total"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change, status, code",
    [
        ({"baselineVerified": False}, 422, "unverified"),
        ({"scope": {}}, 422, "scope"),
        ({"role": "issuer", "scope": {"credentialTypes": ["MembershipCredential"]}}, 422, "scope"),
        ({"validUntil": in_days(-1)}, 422, "invalid"),
    ],
)
async def test_an_appointment_that_breaks_the_rules_is_refused(space, db, change, status, code):  # noqa: F811
    p = await assured(db, "Operator")

    response = await space.hub.sign_in(STEERING).post("/appointments", appointment(p, **change))

    assert (response.status_code, response.json()["code"]) == (status, code)


@pytest.mark.asyncio
async def test_only_an_active_participant_with_the_required_assurance_is_appointed(space, db):  # noqa: F811
    basic = await assured(db, "Basic", "basic")
    p = await seed.member(db, "Suspended")
    await suspend(space, p)

    space.hub.sign_in(STEERING)
    assert (await space.hub.post("/appointments", appointment(basic))).json()["code"] == "assurance"
    assert (await space.hub.post("/appointments", appointment(p))).json()["code"] == "status"
    assert (await space.hub.sign_in(ADMISSION).post("/appointments", appointment(basic))).json()["code"] == "wrongFunction"


@pytest.mark.asyncio
async def test_a_community_is_appointed_with_the_checks_the_issuer_repeats(space, db):  # noqa: F811
    p = await assured(db, "Dairy Initiative")

    async def appointed(**scope) -> dict:
        body = appointment(p, "communityRegistration", scope={"population": "Dairies", **scope})
        return (await space.hub.sign_in(STEERING).post("/appointments", body)).json()["scope"]

    assert await appointed() == {"population": "Dairies", "repeatedChecks": ["existence"]}
    assert (await appointed(repeatedChecks=[]))["repeatedChecks"] == ["existence"]
    assert (await appointed(repeatedChecks=["didControl"]))["repeatedChecks"] == ["existence", "didControl"]


@pytest.mark.asyncio
async def test_an_appointment_past_its_end_no_longer_counts(space, db):  # noqa: F811
    p = await assured(db, "Host")
    held = [await seed.appointment(db, p, role, days=day) for day, role in enumerate(("hostingProvider", "issuer"))]

    async def roles() -> tuple:
        entry = (await space.hub.get(f"/directory/{p.id}")).json()["roles"]
        operators = [o["role"] for o in (await space.hub.get("/operators")).json() if o["participantId"] == str(p.id)]
        listed = [i["sourceId"] for i in (await space.hub.sign_in(STEERING).get("/trusted-issuers/draft")).json()["issuers"] if i["did"] == p.did]
        return entry, operators, listed

    assert await roles() == (["issuer", "hostingProvider"], ["hostingProvider", "issuer"], [str(held[1].id)])
    await db.execute(update(tables.Appointment).where(tables.Appointment.participant_id == p.id).values(valid_until=now()))
    await db.commit()
    assert await roles() == ([], [], [])


@pytest.mark.asyncio
async def test_administrative_actions_name_the_person_who_took_them(space, db):  # noqa: F811
    p = await assured(db, "Operator")
    created = (await space.hub.sign_in(STEERING).post("/appointments", appointment(p))).json()
    await space.hub.post(f"/appointments/{created['id']}/end", {"status": "ended", "reason": "Outages"})
    blocked = (await space.hub.post("/block-list", {"did": "did:web:rogue.example", "reason": "Resale"})).json()
    await space.hub.delete(f"/block-list/{blocked['id']}")

    events = (await db.scalars(select(tables.AuditEvent).order_by(tables.AuditEvent.id))).all()

    assert {e.user_id for e in events} == {STEERING.user.id}
    assert [(e.action, e.subject, e.detail) for e in events] == [
        ("appointment.created", created["id"], "sharedServiceOperator for did:web:operator.example"),
        ("appointment.ended", created["id"], "Outages"),
        ("did.blocked", "did:web:rogue.example", "Resale"),
        ("did.unblocked", "did:web:rogue.example", None),
    ]


# ── Block list and recognised data spaces ─────────────────────────


@pytest.mark.asyncio
async def test_the_block_list_is_for_dids_of_other_data_spaces(space, db):  # noqa: F811
    await seed.participant(db, "Own", did="did:web:own.example")
    space.hub.sign_in(STEERING)
    entry = {"did": "did:web:rogue.example", "dataSpace": "Other Space", "reason": "Resale"}

    assert (await space.hub.post("/block-list", {**entry, "did": "did:web:own.example"})).json()["code"] == "ownParticipant"
    assert (await space.hub.post("/block-list", {**entry, "did": "rogue"})).status_code == 422
    blocked = (await space.hub.post("/block-list", entry)).json()
    assert (await space.hub.post("/block-list", entry)).json()["code"] == "duplicate"
    assert [b["did"] for b in (await space.hub.get("/trusted-issuers/draft")).json()["blockList"]] == ["did:web:rogue.example"]
    assert (await space.hub.delete(f"/block-list/{blocked['id']}")).status_code == 204
    assert (await space.hub.get("/trusted-issuers/draft")).json()["blockList"] == []


@pytest.mark.asyncio
async def test_a_blocked_did_cannot_join(space, db):  # noqa: F811
    former = await seed.participant(db, "Former", did=DID, status="excluded")
    space.hub.sign_in(STEERING)
    assert (await space.hub.post("/block-list", {"did": former.did, "reason": "Resale"})).status_code == 200

    receipt = await space.admitted()

    refused = await space.set_up(receipt)
    assert (refused.status_code, refused.json()["code"]) == (409, "blocked")


@pytest.mark.asyncio
async def test_an_active_recognition_adds_its_issuers_to_the_draft(space):  # noqa: F811
    body = {
        "name": "Forest Data Space",
        "dataSpaceId": "forest",
        "governingAuthority": "Forest Association",
        "issuers": [{"did": "did:web:issuer.forest.example", "name": "Forest Issuer", "population": "Forest members"}],
        "mutual": False,
        "noticeHours": 72,
        "prerequisites": {**MET, "conformanceTestedWith": None},
        "validUntil": in_days(300),
    }

    async def recognised() -> list[dict]:
        entries = (await space.hub.get("/trusted-issuers/draft")).json()["issuers"]
        return [e for e in entries if e["basis"] == "recognisedDataSpace"]

    space.hub.sign_in(STEERING)
    assert (await space.hub.post("/recognised-data-spaces", {**body, "issuers": []})).status_code == 422
    created = (await space.hub.post("/recognised-data-spaces", body)).json()
    path = f"/recognised-data-spaces/{created['id']}"
    assert (await space.hub.post(f"{path}/activation")).json()["code"] == "prerequisites"
    assert (await space.hub.put(f"{path}/prerequisites", MET)).json()["prerequisites"] == MET
    assert await recognised() == []
    assert (await space.hub.post(f"{path}/activation")).json()["status"] == "active"
    assert (await space.hub.put(f"{path}/prerequisites", MET)).json()["code"] == "status"
    [entry] = await recognised()
    assert (entry["did"], entry["name"], entry["credentialTypes"], entry["sourceId"]) == (
        "did:web:issuer.forest.example", "Forest Issuer (Forest Data Space)", ["MembershipCredential"], created["id"])
    # connectors let an issuer speak for the data space named here only
    await space.hub.post("/trusted-issuers/publication")
    signed = payload_of((await space.hub.get("/trusted-issuers/credential")).text)
    assert {i["did"]: i.get("dataSpace") for i in signed["credentialSubject"]["issuers"]}["did:web:issuer.forest.example"] == "forest"
    assert [i["did"] for i in signed["credentialSubject"]["issuers"] if "dataSpace" in i] == ["did:web:issuer.forest.example"]

    assert (await space.hub.post(f"{path}/end", {"reason": ""})).json()["code"] == "reasonRequired"
    assert (await space.hub.post(f"{path}/end", {"reason": "Merged"})).json()["endedReason"] == "Merged"
    assert await recognised() == []
    assert [r["status"] for r in (await space.hub.get("/recognised-data-spaces")).json()] == ["ended"]
    assert (await space.hub.sign_in(user("issuer")).get("/recognised-data-spaces")).status_code == 403


# ── Report and worklist ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_the_report_and_the_worklist_count_what_happened(space, db):  # noqa: F811
    receipt = await space.onboarding.complete()
    suspended, excluded = await seed.member(db, "Suspended"), await seed.member(db, "Excluded")
    await seed.participant(db, "Farmer", entity_type="naturalPerson")
    measure = await suspend(space, suspended)
    await exclude(space, excluded)
    await space.as_member(suspended).post(f"/measures/{measure['id']}/appeal", {"grounds": "No"})

    space.hub.sign_in(ADMISSION)
    report = (await space.hub.get("/reports/current")).json()
    expected = {
        "participants": 3, "naturalPersons": 1, "admissions": 0, "rejections": 0, "suspensions": 1, "exclusions": 1, "withdrawals": 0, "incidents": 0,
        "pendingApplications": 1, "overdueApplications": 0, "credentialsValid": 0, "credentialsSuspended": 1,
    }
    assert {key: report[key] for key in expected} == expected
    work = {item["kind"]: item for item in (await space.hub.get("/worklist")).json()}
    assert {kind: item["count"] for kind, item in work.items()} == {"applicationsInVerification": 1, "suspensions": 1, "pendingAppeals": 1}
    due = (await space.onboarding.application(receipt))["decisionDueAt"]
    assert work["applicationsInVerification"]["next"] == due
    assert (await space.as_member(suspended).get("/worklist")).status_code == 403
    assert (await space.hub.get("/reports/current")).status_code == 403
