"""The admin applies the data space's description to the Federated Catalog."""
import json
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api.core.dataspace_credentials import default_description
from api.core.settings import FederatedCatalogSettings as FCS
from api.core.settings import OnboardingSettings
from api.services.app.catalog_trust_service import catalog_trust_service, differences
from api.services.app.dataspace_service import dataspace_service


def described(*issuers, **names):
    return {"trustedIssuers": [{"id": issuer, "supportedTypes": types} for issuer, types in issuers], **names}


def test_only_what_applying_changes_is_a_difference():
    configuration = described(("did:web:hub", ["A"]), ("did:web:any", ["*"]), dataspaceId="urn:configured")
    published = described(("did:web:hub", ["A", "B"]), ("did:web:any", ["C"]), dataspaceId=None, catalogRole="urn:role")

    assert differences({"configuration": configuration, "runtime": None}, published) == [
        "Catalog role: not set → urn:role", "Trust did:web:hub for B"]
    runtime = described(("did:web:hub", ["A"]), ("did:web:old", ["B"]), dataspaceId="urn:old", catalogRole="urn:role")
    assert differences({"configuration": configuration, "runtime": runtime}, published) == [
        "Data space id: urn:old → urn:configured", "Trust did:web:hub for B", "Stop trusting did:web:old for B"]
    assert differences({"configuration": configuration, "runtime": published}, published) == []


@pytest.fixture
def catalog(monkeypatch):
    """A catalog that starts empty and keeps what is put."""
    monkeypatch.setattr(OnboardingSettings, "mode", "default")
    monkeypatch.setattr(dataspace_service, "description", AsyncMock(side_effect=lambda: default_description()))
    view = {"configuration": described(), "runtime": None, "source": None}

    class Calls(list):
        status = 200
    calls = Calls()

    def answer(request):
        calls.append(request)
        if request.method == "PUT":
            view["runtime"] = json.loads(request.content)
        return httpx.Response(calls.status, json=view)

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real(transport=httpx.MockTransport(answer), **kwargs))
    return calls


@pytest.mark.asyncio
async def test_applying_puts_the_published_list_with_the_hubs_key(catalog):
    assert len((await catalog_trust_service.state())["differences"]) == 3
    assert await catalog_trust_service.apply() == {"differences": []}

    put = catalog[-1]
    assert str(put.url) == f"{FCS.management_url}/v5beta/dataspace"
    assert put.headers["x-api-key"] == FCS.api_key
    assert json.loads(put.content)["sourceUrl"].endswith("/api/v1/dataspace/credentials")
    assert await catalog_trust_service.state() == {"differences": []}


@pytest.mark.asyncio
@pytest.mark.parametrize("status, message", [(400, "could not complete"), (401, "does not accept this hub's access key")])
async def test_a_refusal_of_the_catalog_is_told_without_its_answer(catalog, status, message):
    catalog.status = status
    with pytest.raises(HTTPException) as refused:
        await catalog_trust_service.apply()
    assert refused.value.status_code == 502
    assert message in refused.value.detail and "trustedIssuers" not in refused.value.detail


def test_only_the_admin_sees_and_applies_it():
    from api.main import app
    client = TestClient(app)
    assert client.get("/api/v1/fc/dataspace").status_code in (401, 403)
    assert client.put("/api/v1/fc/dataspace").status_code in (401, 403)
