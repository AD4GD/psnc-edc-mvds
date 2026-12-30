"""Renewal: which hub credentials count as held, and what gets re-issued for managed holders."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from api.core.settings import VerifiableCredentialsSettings
from api.services.app import credential_renewal_service as renewal
from api.services.app.fc_credential_service import fc_credential_service
from api.services.app.vc_generator_service import FEDERATED_CATALOG_CREDENTIAL, MEMBERSHIP_CREDENTIAL

NOW = datetime.now(timezone.utc)
HUB = VerifiableCredentialsSettings.vc_issuer_did


def entry(credential_type, expires_in_days, issuer=HUB, state="ISSUED"):
    return {"state": state, "verifiableCredential": {"credential": {
        "type": ["VerifiableCredential", credential_type],
        "issuer": {"id": issuer},
        "expirationDate": (NOW + timedelta(days=expires_in_days)).isoformat().replace("+00:00", "Z"),
    }}}


def test_a_credential_close_to_expiry_is_not_held():
    held = renewal.held_types([entry(MEMBERSHIP_CREDENTIAL, 300), entry(FEDERATED_CATALOG_CREDENTIAL, 10)], NOW)

    assert MEMBERSHIP_CREDENTIAL in held
    assert FEDERATED_CATALOG_CREDENTIAL not in held


def test_credentials_from_other_issuers_or_not_issued_do_not_count():
    held = renewal.held_types([entry(MEMBERSHIP_CREDENTIAL, 300, issuer="did:web:vc-issuer.gdds.eu"),
                               entry(FEDERATED_CATALOG_CREDENTIAL, 300, state="REVOKED")], NOW)

    assert held == set()


def test_the_catalog_re_requests_a_type_that_expires_soon():
    present = fc_credential_service._present_types([entry("FederatedCatalogCredential", 5)])

    assert "FederatedCatalogCredential" not in present


@pytest.mark.parametrize("expires_in_days, renewed", [(3, {"tenant-1": [MEMBERSHIP_CREDENTIAL]}), (300, {})])
@pytest.mark.asyncio
async def test_a_tenants_membership_is_renewed_only_when_due(expires_in_days, renewed):
    connector = SimpleNamespace(participant_context_id="tenant-1", participant_id="p-1", did="did:web:t1", id="c-1", name="t1")
    with patch.object(renewal.async_postgres_service, "list_virtual_connectors", AsyncMock(return_value=[connector])), \
            patch.object(renewal.async_postgres_service, "get_participant", AsyncMock(return_value=None)), \
            patch("api.services.app.vc_saver_service.vc_saver_service") as saver, \
            patch.object(renewal, "build_membership_claims", return_value={"name": "t1"}), \
            patch.object(renewal.VCS, "credential_types", None):
        saver.memberships_moved_to_v2 = AsyncMock(return_value=False)
        saver.list_identity_hub_credentials = AsyncMock(return_value=[entry(MEMBERSHIP_CREDENTIAL, expires_in_days)])
        saver.generate_and_store = AsyncMock(return_value=[{"credential_metadata": {"raw_vc": "manifest"}}])
        saver.push_to_identity_hub = AsyncMock()

        result = await renewal.credential_renewal_service.renew_virtual_connectors()

    assert result == {"renewed": renewed, "failed": {}}
    assert saver.push_to_identity_hub.await_count == len(renewed)
    if renewed:
        assert saver.generate_and_store.await_args.args[1:3] == ([MEMBERSHIP_CREDENTIAL], {MEMBERSHIP_CREDENTIAL: {"name": "t1"}})


@pytest.mark.asyncio
async def test_nothing_is_issued_where_the_hub_issues_no_tenant_credentials():
    with patch.object(renewal.VCS, "credential_types", []), \
            patch.object(renewal.async_postgres_service, "list_virtual_connectors", AsyncMock()) as listing:
        assert await renewal.credential_renewal_service.renew_virtual_connectors() == {"renewed": {}, "failed": {}}
    listing.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_membership_is_not_renewed_once_api_v2_issues_memberships():
    connector = SimpleNamespace(participant_context_id="tenant-1", participant_id="p-1", did="did:web:t1", id="c-1", name="t1")
    with patch.object(renewal.async_postgres_service, "list_virtual_connectors", AsyncMock(return_value=[connector])), \
            patch.object(renewal.async_postgres_service, "get_participant", AsyncMock(return_value=None)), \
            patch.object(renewal.async_postgres_service, "list_issued_credentials", AsyncMock(return_value=[])), \
            patch("api.services.app.vc_saver_service.vc_saver_service") as saver, \
            patch.object(renewal, "build_membership_claims", return_value={"name": "t1"}), \
            patch.object(renewal.VCS, "credential_types", None):
        saver.memberships_moved_to_v2 = AsyncMock(return_value=True)
        saver.list_identity_hub_credentials = AsyncMock(return_value=[entry(MEMBERSHIP_CREDENTIAL, 3)])
        saver.generate_and_store = AsyncMock(return_value=[])
        result = await renewal.credential_renewal_service.renew_virtual_connectors()

    assert result == {"renewed": {}, "failed": {}}
    saver.generate_and_store.assert_not_awaited()
