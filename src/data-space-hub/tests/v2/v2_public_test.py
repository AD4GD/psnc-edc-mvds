"""Public pages: directory, directory summary, operators, trusted issuer list."""
import pytest
from api.v2 import db as tables

from . import seed


@pytest.mark.asyncio
async def test_the_directory_lists_only_listed_participants_that_are_still_members(hub, db):
    await seed.participant(db, "Beta Farms")
    await seed.participant(db, "Alpha Coop", status="suspended")
    await seed.participant(db, "Gamma Labs", status="withdrawing")
    await seed.participant(db, "Onboarding Ltd", status="onboarding", listed=False)
    await seed.participant(db, "Gone GmbH", status="withdrawn", country="DE")
    await seed.participant(db, "Excluded SA", status="excluded")

    response = await hub.get("/directory")

    assert response.status_code == 200
    assert [e["name"] for e in response.json()["items"]] == ["Alpha Coop", "Beta Farms", "Gamma Labs"]
    assert response.json()["total"] == 3


@pytest.mark.asyncio
async def test_the_directory_filters_and_pages(hub, db):
    for i in range(30):
        await seed.participant(db, f"Farm {i:02d}", country="NL" if i % 3 == 0 else "PL")
    await seed.participant(db, "Jan Kowalski", entity_type="naturalPerson")

    first = (await hub.get("/directory?limit=10")).json()
    third = (await hub.get("/directory?offset=20&limit=10")).json()
    dutch = (await hub.get("/directory?country=NL&limit=100")).json()
    persons = (await hub.get("/directory?entityType=naturalPerson")).json()
    found = (await hub.get("/directory?q=FARM 1")).json()
    by_did = (await hub.get("/directory?q=did:web:farm-07")).json()
    literal = (await hub.get("/directory?q=%25")).json()

    assert first["total"] == 31 and len(first["items"]) == 10
    assert [e["name"] for e in third["items"]] == [f"Farm {i:02d}" for i in range(20, 30)]
    assert dutch["total"] == 10
    assert [e["name"] for e in persons["items"]] == ["Jan Kowalski"]
    assert found["total"] == 10
    assert [e["name"] for e in by_did["items"]] == ["Farm 07"]
    assert literal["total"] == 0


@pytest.mark.asyncio
async def test_a_directory_entry_names_its_community_and_its_roles(hub, db):
    community = await seed.participant(db, "Dairy Initiative")
    member = await seed.participant(db, "Small Dairy", member_of=community)
    await seed.appointment(db, community, "communityRegistration")
    await seed.appointment(db, community, "issuer")
    await seed.appointment(db, community, "hostingProvider", status="ended")

    entry = (await hub.get(f"/directory/{member.id}")).json()
    community_entry = (await hub.get(f"/directory/{community.id}")).json()

    assert entry == {
        "participantId": str(member.id),
        "did": "did:web:small-dairy.example",
        "name": "Small Dairy",
        "country": "PL",
        "entityType": "legalEntity",
        "connectorEndpoint": "https://small-dairy.example/api/dsp",
        "memberOf": {"participantId": str(community.id), "name": "Dairy Initiative"},
        "roles": [],
        "listedSince": "2026-06-01T09:00:00.000Z",
    }
    assert community_entry["roles"] == ["issuer", "communityRegistration"]
    assert "memberOf" not in community_entry


@pytest.mark.asyncio
async def test_a_participant_that_is_not_listed_is_not_found(hub, db):
    hidden = await seed.participant(db, "Hidden", status="onboarding", listed=False)

    for path in (f"/directory/{hidden.id}", "/directory/not-a-uuid", "/directory/00000000-0000-0000-0000-000000000000"):
        response = await hub.get(path)
        assert response.status_code == 404
        assert response.json() == {"code": "notFound", "message": "Not listed in the directory."}


@pytest.mark.asyncio
async def test_the_directory_summary_counts_what_the_directory_lists(hub, db):
    community = await seed.participant(db, "Wine Initiative", country="IT")
    await seed.appointment(db, community, "communityRegistration")
    await seed.participant(db, "Vineyard", country="IT", member_of=community)
    await seed.participant(db, "Maria Rossi", country="FR", entity_type="naturalPerson")
    await seed.participant(db, "Not yet", country="ES", status="onboarding", listed=False)

    summary = (await hub.get("/directory-summary")).json()

    assert summary == {"participants": 3, "naturalPersons": 1, "communities": 1, "countries": ["FR", "IT"]}


@pytest.mark.asyncio
async def test_operators_are_the_active_appointments_except_community_registration(hub, db):
    pcss = await seed.participant(db, "PCSS", did="did:web:pcss.example")
    host = await seed.participant(db, "Host Co")
    await seed.appointment(db, pcss, "issuer", scope={"credentialTypes": ["MembershipCredential"]})
    await seed.appointment(db, host, "hostingProvider", days=1)
    await seed.appointment(db, pcss, "sharedServiceOperator", scope={"service": "Catalogue"}, days=2)
    await seed.appointment(db, host, "sharedServiceOperator", days=3)
    await seed.appointment(db, host, "communityRegistration", days=4)
    await seed.appointment(db, host, "issuer", status="suspended", days=5)

    operators = (await hub.get("/operators")).json()

    assert [(o["operator"], o["role"], o["service"]) for o in operators] == [
        ("PCSS", "issuer", "Issuer service"),
        ("Host Co", "hostingProvider", "Hosting"),
        ("PCSS", "sharedServiceOperator", "Catalogue"),
        ("Host Co", "sharedServiceOperator", "Shared service"),
    ]
    assert operators[0] == {
        "participantId": str(pcss.id),
        "role": "issuer",
        "service": "Issuer service",
        "operator": "PCSS",
        "did": "did:web:pcss.example",
        "since": "2026-06-01T09:00:00.000Z",
    }


@pytest.mark.asyncio
async def test_the_trusted_issuer_list_is_the_latest_published_version(hub, db):
    before = await hub.get("/trusted-issuers")
    entry = {
        "id": "til-governing-authority",
        "did": "did:web:governance.example",
        "name": "CEADS governing authority",
        "credentialTypes": ["MembershipCredential"],
        "population": "All participants",
        "validFrom": "2026-01-01T00:00:00Z",
        "validUntil": "2028-03-31T23:59:59Z",
        "basis": "governingAuthority",
    }
    blocked = {"id": "b-1", "did": "did:web:bad.example", "dataSpace": "Other", "reason": "Fraud", "addedAt": "2026-05-01T00:00:00Z"}
    for version, issuers in ((1, []), (2, [entry])):
        db.add(
            tables.TrustedIssuerListVersion(
                version=version, published_at=seed.T0, signed_by="did:web:governance.example", issuers=issuers, block_list=[blocked]
            )
        )
    await db.commit()

    after = (await hub.get("/trusted-issuers")).json()

    assert before.status_code == 404
    assert before.json() == {"code": "notPublished", "message": "The governing authority has not published the trusted issuer list yet (9.3)."}
    assert after["version"] == 2
    assert after["issuers"][0]["validFrom"] == "2026-01-01T00:00:00.000Z"
    assert "sourceId" not in after["issuers"][0]
    assert after["blockList"] == [{**blocked, "addedAt": "2026-05-01T00:00:00.000Z"}]
