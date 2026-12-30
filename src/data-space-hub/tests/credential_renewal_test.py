"""Renewal: which hub credentials count as held, and what gets re-issued for managed holders."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from api.core.settings import VerifiableCredentialsSettings
from api.services.app import credential_renewal_service as renewal
from api.services.app.fc_credential_service import fc_credential_service
from api.services.app.vc_generator_service import DATAPROCESSOR_CREDENTIAL, MEMBERSHIP_CREDENTIAL

NOW = datetime.now(timezone.utc)
HUB = VerifiableCredentialsSettings.vc_issuer_did


def entry(credential_type, expires_in_days, issuer=HUB, state="ISSUED"):
    return {"state": state, "verifiableCredential": {"credential": {
        "type": ["VerifiableCredential", credential_type],
        "issuer": {"id": issuer},
        "expirationDate": (NOW + timedelta(days=expires_in_days)).isoformat().replace("+00:00", "Z"),
    }}}


def test_a_credential_close_to_expiry_is_not_held():
    held = renewal.held_types([entry(MEMBERSHIP_CREDENTIAL, 300), entry(DATAPROCESSOR_CREDENTIAL, 10)], NOW)

    assert MEMBERSHIP_CREDENTIAL in held
    assert DATAPROCESSOR_CREDENTIAL not in held


def test_credentials_from_other_issuers_or_not_issued_do_not_count():
    held = renewal.held_types([entry(MEMBERSHIP_CREDENTIAL, 300, issuer="did:web:vc-issuer.gdds.eu"),
                               entry(DATAPROCESSOR_CREDENTIAL, 300, state="REVOKED")], NOW)

    assert held == set()


def test_the_catalog_re_requests_a_type_that_expires_soon():
    present = fc_credential_service._present_types([entry("FederatedCatalogCredential", 5)])

    assert "FederatedCatalogCredential" not in present


@pytest.mark.asyncio
async def test_a_tenant_gets_only_the_types_due_and_keeps_its_declared_claims():
    connector = SimpleNamespace(participant_context_id="tenant-1", participant_id="p-1", did="did:web:t1", id="c-1", name="t1")
    declared = SimpleNamespace(credential_type=DATAPROCESSOR_CREDENTIAL, issued_at=NOW,
                               credential_metadata={"claims": {"region": "pl", "purpose": "science"}})
    records = [{"credential_metadata": {"raw_vc": "manifest"}}]
    with patch.object(renewal.async_postgres_service, "list_virtual_connectors", AsyncMock(return_value=[connector])), \
            patch.object(renewal.async_postgres_service, "get_participant", AsyncMock(return_value=None)), \
            patch.object(renewal.async_postgres_service, "list_issued_credentials", AsyncMock(return_value=[declared])), \
            patch("api.services.app.vc_saver_service.vc_saver_service") as saver, \
            patch.object(renewal, "build_membership_claims", return_value={"name": "t1"}), \
            patch.object(renewal.VCS, "credential_types", None):
        saver.list_identity_hub_credentials = AsyncMock(return_value=[
            entry(MEMBERSHIP_CREDENTIAL, 300), entry(DATAPROCESSOR_CREDENTIAL, 3)])
        saver.generate_and_store = AsyncMock(return_value=records)
        saver.push_to_identity_hub = AsyncMock()

        result = await renewal.credential_renewal_service.renew_virtual_connectors()

    assert result == {"renewed": {"tenant-1": [DATAPROCESSOR_CREDENTIAL]}, "failed": {}}
    types, claims = saver.generate_and_store.await_args.args[1:3]
    assert types == [DATAPROCESSOR_CREDENTIAL]
    assert claims[DATAPROCESSOR_CREDENTIAL]["region"] == "pl" and claims[DATAPROCESSOR_CREDENTIAL]["purpose"] == "science"
    saver.push_to_identity_hub.assert_awaited_once()


@pytest.mark.asyncio
async def test_on_sage_the_hub_renews_only_the_data_processor_credential():
    connector = SimpleNamespace(participant_context_id="tenant-1", participant_id="p-1", did="did:web:t1", id="c-1", name="t1")
    declared = SimpleNamespace(credential_type=DATAPROCESSOR_CREDENTIAL, issued_at=NOW,
                               credential_metadata={"claims": {"region": "PL", "purpose": "https://w3id.org/dpv#ScientificResearch"}})
    with patch.object(renewal.async_postgres_service, "list_virtual_connectors", AsyncMock(return_value=[connector])), \
            patch.object(renewal.async_postgres_service, "get_participant", AsyncMock(return_value=None)), \
            patch.object(renewal.async_postgres_service, "list_issued_credentials", AsyncMock(return_value=[declared])), \
            patch("api.services.app.vc_saver_service.vc_saver_service") as saver, \
            patch.object(renewal, "build_membership_claims", return_value={"name": "t1"}), \
            patch.object(renewal.VCS, "credential_types", [DATAPROCESSOR_CREDENTIAL]):
        saver.list_identity_hub_credentials = AsyncMock(return_value=[entry("TrustedParticipantCredential", 300)])
        saver.generate_and_store = AsyncMock(return_value=[{"credential_metadata": {"raw_vc": "manifest"}}])
        saver.push_to_identity_hub = AsyncMock()

        result = await renewal.credential_renewal_service.renew_virtual_connectors()

    assert result == {"renewed": {"tenant-1": [DATAPROCESSOR_CREDENTIAL]}, "failed": {}}
    assert saver.generate_and_store.await_args.args[1] == [DATAPROCESSOR_CREDENTIAL]


@pytest.mark.asyncio
async def test_nothing_is_issued_where_the_hub_issues_no_tenant_credentials():
    with patch.object(renewal.VCS, "credential_types", []), \
            patch.object(renewal.async_postgres_service, "list_virtual_connectors", AsyncMock()) as listing:
        assert await renewal.credential_renewal_service.renew_virtual_connectors() == {"renewed": {}, "failed": {}}
    listing.assert_not_awaited()
