"""Who acts as the issuer: the first one (1.2), the caller's appointment (9.3) and its population (9.2, P8)."""
import sys
from uuid import UUID

import pytest
import pytest_asyncio
from api.core.settings import ProjectSettings
from api.services.app import vc_saver_service
from api.v2 import db as tables
from api.v2.clock import now
from api.v2.services import roles
from fastapi import HTTPException
from sqlalchemy import delete, select, update

from . import seed
from .conftest import ADMISSION, STEERING, user
from .fakes import payload_of
from .v2_applications_test import onboarding  # noqa: F401
from .v2_participation_test import in_days
from .v2_setup_test import space  # noqa: F401


def first_issuer(**change) -> dict:
    checked = now().isoformat()
    return {
        "organisation": {
            "entityType": "legalEntity",
            "legalName": "PCSS",
            "legalIdentifier": {"type": "vat", "value": "PL7770002062"},
            "country": "PL",
            "contact": {"name": "Ewa Kowalska", "email": "ewa@pcss.example"},
            "publicAdministration": False,
        },
        "agreement": {"version": "0.2-draft", "signedAt": checked, "signedBy": "Ewa Kowalska"},
        "checks": [
            {"id": "existence", "evidence": "Entry in the KRS.", "checkedAt": checked},
            {"id": "authorisation", "evidence": "Listed in the KRS.", "checkedAt": checked, "substantialEvidence": "registerAuthority"},
            {"id": "agreement", "evidence": "Signed on paper.", "checkedAt": checked},
        ],
        "scope": {"credentialTypes": ["MembershipCredential"], "population": "All participants"},
        "validUntil": in_days(700),
        "baselineVerified": True,
        "roleRequirementsVerified": True,
        **change,
    }


async def appoint(space, **change):  # noqa: F811
    return await space.hub.sign_in(STEERING).post("/appointments/first-issuer", first_issuer(**change))


@pytest_asyncio.fixture
async def empty(space, db):  # noqa: F811
    """A data space before its first issuer."""
    for table in (tables.Appointment, tables.Participant):
        await db.execute(delete(table))
    await db.commit()
    return space


@pytest.mark.asyncio
async def test_the_steering_function_appoints_the_first_issuer_of_an_empty_data_space(empty, db):
    created = await appoint(empty)
    assert created.status_code == 200, created.text
    appointed = created.json()
    assert (appointed["role"], appointed["did"], appointed["status"]) == ("issuer", ProjectSettings.issuer_did, "active")

    participant = (await empty.hub.get(f"/participants/{appointed['participantId']}")).json()
    assert (participant["status"], participant["assuranceLevel"]) == ("active", "substantial") and "listedSince" not in participant
    app = (await empty.hub.get(f"/applications/{participant['applicationId']}")).json()
    assert (app["decision"]["decidedBy"], {c["checkedBy"] for c in app["checks"][:3]}) == ("Steering function", {"Steering function"})
    [credential] = (await db.scalars(select(tables.Credential))).unique().all()
    assert credential.issuer_id is None and payload_of(credential.jwt)["iss"] == f"{ProjectSettings.issuer_did}:governance"
    assert empty.onboarding.accounts.participants == {"kc-1": appointed["participantId"]}
    assert "Temporary-1" in empty.onboarding.mailer.sent[-1][2]

    operator = user("issuer", issuer_id=appointed["participantId"])
    assert (await empty.hub.sign_in(operator).get("/session")).json()["roles"] == ["issuer"]
    assert (await appoint(empty)).json()["code"] == "issuerAppointed"
    await empty.as_member(await db.get(tables.Participant, UUID(appointed["participantId"]))).post(
        f"/participants/{appointed['participantId']}/conformance-tests"
    )
    assert (await empty.hub.get(f"/directory/{appointed['participantId']}")).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change, status, code",
    [
        ({"checks": []}, 422, "checks"),
        ({"checks": [{**c, "substantialEvidence": None} for c in first_issuer()["checks"]]}, 422, "assurance"),
        ({"scope": {"credentialTypes": ["DelegationCredential"], "population": "All"}}, 422, "scope"),
        ({"scope": {"credentialTypes": ["MembershipCredential"]}}, 422, "scope"),
        ({"baselineVerified": False}, 422, "unverified"),
        ({"agreement": {"version": "0.1", "signedAt": now().isoformat(), "signedBy": "Ewa"}}, 409, "version"),
    ],
)
async def test_the_first_issuer_meets_the_same_requirements_as_any_other(empty, db, change, status, code):
    response = await appoint(empty, **change)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert await db.scalar(select(tables.Participant)) is None


@pytest.mark.asyncio
async def test_only_the_steering_function_appoints_the_first_issuer(empty):
    refused = await empty.hub.sign_in(ADMISSION).post("/appointments/first-issuer", first_issuer())

    assert refused.json()["code"] == "wrongFunction"


@pytest.mark.asyncio
@pytest.mark.parametrize("ended", [{"status": "ended"}, {"status": "suspended"}, {"valid_until": now()}])
async def test_the_role_of_the_issuer_ends_with_its_appointment(space, db, ended):  # noqa: F811
    receipt = await space.onboarding.complete()
    await db.execute(update(tables.Appointment).values(**ended))
    await db.commit()

    assert (await space.hub.sign_in(space.issuer_user).get("/session")).json()["roles"] == []
    assert (await space.onboarding.check(receipt, "existence")).status_code == 403


@pytest.mark.asyncio
async def test_an_issuer_for_its_own_members_only_serves_nobody_else(space, db):  # noqa: F811
    receipt = await space.onboarding.complete()
    held = await db.scalar(select(tables.Appointment))
    held.scope = {**held.scope, "membersOnly": True}
    await db.commit()
    stranger, member = await seed.participant(db, "Stranger"), await seed.participant(db, "Member", member_of=space.issuer)

    async def change(p):
        request = (await space.as_member(p).post(f"/participants/{p.id}/change-requests", {"legalName": f"New {p.legal_name}"})).json()
        return await space.hub.sign_in(space.issuer_user).post(f"/change-requests/{request['id']}/decision", {"outcome": "approved"})

    assert (await space.onboarding.check(receipt, "existence")).json()["code"] == "outOfScope"
    assert (await change(stranger)).json()["code"] == "outOfScope"
    assert (await change(member)).status_code == 200


@pytest.mark.asyncio
async def test_api_v1_issues_no_membership_once_an_issuer_is_appointed(space, sessions, monkeypatch, db):  # noqa: F811
    monkeypatch.setattr(sys.modules[type(vc_saver_service).__module__], "AsyncSessionLocal", sessions)

    assert await roles.issuer_was_appointed(db)
    with pytest.raises(HTTPException) as refused:
        await vc_saver_service.assert_membership_issuable()
    assert refused.value.status_code == 409

    await db.execute(delete(tables.Appointment))
    await db.commit()
    await vc_saver_service.assert_membership_issuable()
