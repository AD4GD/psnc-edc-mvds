"""The admin's screen with the Federated Catalog's own credentials."""
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from api.core.settings import FederatedCatalogSettings as FCS
from api.core.settings import OnboardingSettings, VerifiableCredentialsSettings
from api.models.dto.requests import DeleteCredentialRequest
from api.services.app import connector_credentials_service as service
from api.services.app.catalog_credentials_service import catalog_credentials_service
from api.services.app.fc_credential_service import fc_credential_service

HUB = VerifiableCredentialsSettings.vc_issuer_did
ACCESS = (FCS.participant_context_id, FCS.identity_hub_identity_url, FCS.identity_hub_api_key)


def entry(credential_type, issuer=HUB, expires="2099-01-01T00:00:00Z"):
    credential = {"id": f"urn:{credential_type}", "type": ["VerifiableCredential", credential_type], "issuer": {"id": issuer},
                  "issuanceDate": "2026-01-01T00:00:00Z", "expirationDate": expires}
    return {"id": f"ih-{credential_type}", "state": 500, "verifiableCredential": {"credential": credential}}


@pytest.fixture(params=["default", "ishare"])
def mode(request, monkeypatch):
    monkeypatch.setattr(OnboardingSettings, "mode", request.param)
    return request.param


@pytest.fixture
def identity_hub():
    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=[])) as listing, \
            patch.object(service.vc_saver_service, "push_to_identity_hub", AsyncMock()) as push, \
            patch.object(fc_credential_service, "ensure_participant_context", AsyncMock()), \
            patch.object(fc_credential_service, "generate", AsyncMock(side_effect=lambda types: [({"made": types}, types[0])])), \
            patch.object(service, "_identity_hub", AsyncMock(side_effect=lambda method, *_, **__: service.httpx.Response(204 if method == "DELETE" else 201))) as call:
        call.listing, call.push = listing, push
        yield call


@pytest.mark.asyncio
async def test_it_shows_the_types_the_catalog_may_hold(mode, identity_hub):
    identity_hub.listing.return_value = [entry("FederatedCatalogCredential", expires="2026-01-02T00:00:00Z"), entry("DataProcessorCredential")]

    state = await catalog_credentials_service.catalog_state()

    other = "TrustedParticipantCredential" if mode == "ishare" else "MembershipCredential"
    assert state["holder_did"] == FCS.did
    assert [(r["type"], r["state"]) for r in state["credentials"]] == [
        (other, "missing"), ("DataProcessorCredential", "valid"), ("FederatedCatalogCredential", "expired")]
    identity_hub.listing.assert_awaited_once_with(*ACCESS)


@pytest.mark.asyncio
async def test_the_hub_issues_its_own_type_and_replaces_the_old_one(mode, identity_hub):
    identity_hub.listing.return_value = [entry("FederatedCatalogCredential")]

    orders = await catalog_credentials_service.catalog_order(["FederatedCatalogCredential"])

    assert orders == [{"type": "FederatedCatalogCredential", "outcome": "issued"}]
    identity_hub.push.assert_awaited_once_with('{"made": ["FederatedCatalogCredential"]}', *ACCESS)
    assert [c.args[0] for c in identity_hub.await_args_list] == ["DELETE"]


@pytest.mark.asyncio
async def test_the_credential_with_the_catalog_role_is_ordered_from_its_issuer(mode, identity_hub):
    if mode == "default":
        with pytest.raises(service.HTTPException, match="Not used"):
            await catalog_credentials_service.catalog_order(["TrustedParticipantCredential"])
        return

    orders = await catalog_credentials_service.catalog_order(["TrustedParticipantCredential"])

    assert orders[0]["outcome"] == "requested"
    assert identity_hub.await_args.kwargs["json"]["issuerDid"] == VerifiableCredentialsSettings.ishare_issuer_did


@pytest.mark.asyncio
async def test_the_catalog_orders_only_what_the_admin_gave_it(stored, mode, identity_hub):
    stored.description = {"credentials": [
        {"type": "MembershipCredential", "issuer": HUB}, {"type": "DataProcessorCredential", "issuer": HUB, "holders": ["federated-catalog"]}]}

    assert [r["type"] for r in (await catalog_credentials_service.catalog_state())["credentials"]] == ["DataProcessorCredential"]
    with pytest.raises(service.HTTPException, match="Not used"):
        await catalog_credentials_service.catalog_order(["MembershipCredential"])


@pytest.mark.asyncio
async def test_the_address_in_a_request_is_ignored(mode, identity_hub):
    identity_hub.listing.return_value = [entry("FederatedCatalogCredential")]

    await catalog_credentials_service.catalog_delete(DeleteCredentialRequest(
        resource_id="ih-FederatedCatalogCredential", identity_hub_identity_url="https://attacker.example", identity_hub_api_key="x"))

    identity_hub.listing.assert_awaited_once_with(*ACCESS)
    assert identity_hub.await_args.args[1].startswith(FCS.identity_hub_identity_url)


@pytest.mark.parametrize("method, action", [("GET", "state"), ("POST", "order"), ("POST", "order-status"), ("POST", "delete")])
def test_only_the_admin_reaches_it(method, action):
    from api.main import app

    assert TestClient(app).request(method, f"/api/v1/fc/credentials/{action}", json={}).status_code in (401, 403)
