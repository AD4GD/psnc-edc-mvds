"""The Federated Catalog crawls the connectors of the listed participants with a valid membership (11.1, 12.1)."""
from types import SimpleNamespace

import httpx
import pytest
from api.core.settings import FederatedCatalogSettings
from api.services.clients.federated_catalog_service import FederatedCatalogService
from api.v2 import db as tables
from api.v2.services.catalogue import CatalogueError, CatalogueUnreachable, FederatedCatalogue
from sqlalchemy import select

from . import seed
from .conftest import ADMISSION
from .fakes import DID
from .v2_applications_test import onboarding  # noqa: F401
from .v2_participation_test import approved_change, credentials, exclude, suspend
from .v2_setup_test import DSP, space  # noqa: F401


async def listed_member(space, sessions, db, name: str = "Green Fields", **values):  # noqa: F811
    """A participant that the catalogue already knows."""
    p = await seed.member(db, name, **values)
    await space.maintain(sessions)
    assert space.hub.catalogue.entries[p.did] == p.dsp_endpoint
    return p


@pytest.mark.asyncio
async def test_a_participant_enters_the_catalogue_when_it_becomes_active(space):  # noqa: F811
    app = await space.member()
    assert app["stage"] == "testing" and space.hub.catalogue.entries == {}

    tested = await space.as_applicant(app).post(f"/applications/{app['id']}/conformance-tests")

    assert tested.json()["stage"] == "active"
    assert space.hub.catalogue.entries == {DID: DSP}


@pytest.mark.asyncio
async def test_the_catalogue_follows_a_new_endpoint_and_a_new_did(space, sessions, db):  # noqa: F811
    p = await listed_member(space, sessions, db)
    endpoints = {"dspEndpoint": "https://new.example/dsp", "credentialService": "https://new.example/wallet"}

    await space.as_member(p).put(f"/participants/{p.id}/connector", endpoints)
    assert space.hub.catalogue.entries == {p.did: "https://new.example/dsp"}

    await approved_change(space, p, did="did:web:new.example")
    assert space.hub.catalogue.entries == {"did:web:new.example": "https://new.example/dsp"}


@pytest.mark.asyncio
async def test_a_suspended_participant_leaves_the_catalogue_until_the_suspension_is_lifted(space, sessions, db):  # noqa: F811
    p = await listed_member(space, sessions, db)

    measure = await suspend(space, p)
    assert space.hub.catalogue.entries == {}

    await space.hub.sign_in(ADMISSION).post(f"/measures/{measure['id']}/lift", {"reason": "Fixed."})
    assert space.hub.catalogue.entries == {p.did: p.dsp_endpoint}


@pytest.mark.asyncio
async def test_a_participant_leaves_the_catalogue_with_its_membership(space, sessions, db):  # noqa: F811
    revoked, excluded = await listed_member(space, sessions, db), await listed_member(space, sessions, db, "Blue Fields")

    [credential] = await credentials(space, revoked)
    await space.hub.post(f"/credentials/{credential['id']}/revocation", {"reason": "Key leaked"})
    assert space.hub.catalogue.entries == {excluded.did: excluded.dsp_endpoint}

    await exclude(space, excluded)
    assert space.hub.catalogue.entries == {}


@pytest.mark.asyncio
async def test_what_the_catalogue_missed_is_told_later(space, sessions, db):  # noqa: F811
    p = await listed_member(space, sessions, db)
    new = await seed.member(db, "Blue Fields")
    space.hub.catalogue.down = True
    measure = await suspend(space, p)
    assert measure["state"] == "open" and space.hub.catalogue.entries == {p.did: p.dsp_endpoint}

    space.hub.catalogue.down = False
    await space.maintain(sessions)

    assert space.hub.catalogue.entries == {new.did: new.dsp_endpoint}


@pytest.mark.asyncio
async def test_a_refused_entry_does_not_hold_up_the_others(space, sessions, db):  # noqa: F811
    p = await listed_member(space, sessions, db)
    new = await seed.member(db, "Blue Fields")
    space.hub.catalogue.keeps = {p.did}

    await exclude(space, p)

    assert space.hub.catalogue.entries == {p.did: p.dsp_endpoint, new.did: new.dsp_endpoint}


@pytest.mark.asyncio
async def test_a_late_removal_spares_the_entry_of_a_readmitted_organisation(space, sessions, db):  # noqa: F811
    former = await listed_member(space, sessions, db)
    space.hub.catalogue.keeps = {former.did}
    await exclude(space, former)
    readmitted = await seed.member(db, "Green Fields again", did=former.did)
    await space.maintain(sessions)

    space.hub.catalogue.keeps = set()
    await space.maintain(sessions)

    assert space.hub.catalogue.entries == {former.did: readmitted.dsp_endpoint}
    registered = await db.scalars(select(tables.CatalogueEntry.participant_id).where(tables.CatalogueEntry.did.is_not(None)))
    assert registered.all() == [readmitted.id]


@pytest.mark.asyncio
async def test_a_catalogue_that_finds_participants_itself_is_not_told(space, sessions, db):  # noqa: F811
    space.hub.catalogue.finds_them_itself = True
    await seed.member(db, "Green Fields")

    await space.maintain(sessions)

    assert space.hub.catalogue.entries == {}
    assert await db.scalar(select(tables.CatalogueEntry)) is None


@pytest.fixture
def federated_catalog(monkeypatch):
    """Records the requests to the Federated Catalog and answers them with `answer`."""
    catalog = SimpleNamespace(requests=[], answer=httpx.Response(204))

    async def post(self, url, headers=None, json=None):
        catalog.requests.append((url.removeprefix(FederatedCatalogSettings.targets_url), json))
        if isinstance(catalog.answer, Exception):
            raise catalog.answer
        return catalog.answer

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    return catalog


@pytest.mark.asyncio
async def test_the_federated_catalog_gets_the_versioned_address(federated_catalog):
    await FederatedCatalogue().register(DID, DSP)
    await FederatedCatalogService().create_target_node(DID, "https://connector.example/api/dsp", "tenant")
    await FederatedCatalogue().remove(DID)

    protocols = {"supportedProtocols": ["dataspace-protocol-http:2025-1"]}
    assert federated_catalog.requests == [
        ("/v1/targets", {"participantId": DID, "url": f"{DSP}/2025-1", **protocols}),
        ("/v1/targets", {"participantId": DID, "url": "https://connector.example/api/dsp/tenant/2025-1", **protocols}),
        ("/v1/targets/delete", {"participantId": DID}),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("answer, error", [(httpx.ConnectError("refused"), CatalogueUnreachable), (httpx.Response(500, text="Oops"), CatalogueError)])
async def test_a_failure_of_the_federated_catalog_is_reported(federated_catalog, answer, error):
    federated_catalog.answer = answer

    with pytest.raises(error):
        await FederatedCatalogue().register(DID, DSP)
