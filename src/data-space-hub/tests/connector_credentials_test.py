"""Connector screen: state with the revocation bit, ordering, order outcome. The iSHARE profile unless a test says otherwise."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api.core.dataspace_credentials import DATAPROCESSOR_CREDENTIAL, MEMBERSHIP_CREDENTIAL, DataspaceDescription, hub_schema_url
from api.core.settings import OnboardingSettings, VerifiableCredentialsSettings
from api.models.dto.requests import DataProcessorClaimsRequest, DeleteCredentialRequest, IdentityHubAccessRequest, OrderCredentialsRequest, OrderedCredential, OrderStatusRequest
from api.services.app import connector_credentials_service as service
from api.services.app.connector_credentials_service import by_type, connector_credentials_service, identity_hub_access
from api.services.app.dataspace_service import dataspace_service
from api.services.app.status_list_service import STATUS_LIST_SIZE, bit_is_set, decode_list, encode_list
from api.services.app.vc_generator_service import build_dataprocessor_claims, build_membership_claims
from api.services.helper import get_onboarding_participant, require_admin_token

# The revocation list of vc-issuer.gdds.eu as served on 2026-12-18: the Identity Hub still held the credential at index 6
# as ISSUED while this list had its bit set; index 127192 belonged to the credential issued the same day.
REAL_LIST = (Path(__file__).parent / "fixtures" / "ishare-revocation-list-2026-12-18.jwt").read_text()
ISSUER = "did:web:vc-issuer.gdds.eu"
LIST_URL = "https://vc-issuer.gdds.eu/status-list/673cbedb-8be7-4823-bcd1-df5570ef2e21"
RESEARCH = "https://w3id.org/dpv#ScientificResearch"
NOW = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)


def entry(credential_type, *, id=None, issued="2026-12-18T12:13:49Z", expires="2027-11-05T14:11:01Z", index=None, state=500, issuer=ISSUER,
          purpose="revocation", list_url=LIST_URL, created_at=1):
    credential = {"id": id or f"urn:uuid:{uuid4()}", "type": ["VerifiableCredential", credential_type], "issuer": {"id": issuer},
                  "issuanceDate": issued, "expirationDate": expires}
    if index is not None:
        credential["credentialStatus"] = [{"id": f"{list_url}#{index}", "type": "BitstringStatusListEntry", "statusPurpose": purpose,
                                           "statusListIndex": str(index), "statusListCredential": list_url}]
    return {"id": f"ih-{credential['id']}", "state": state, "createdAt": created_at, "verifiableCredential": {"credential": credential}}


@pytest.fixture(autouse=True)
def issuer(monkeypatch):
    """Serves the real revocation list; `fetched` records every request that reached the network layer."""
    served = SimpleNamespace(fetched=[], status=200)

    def handler(request):
        served.fetched.append(str(request.url))
        return httpx.Response(served.status, text=REAL_LIST)

    real = httpx.AsyncClient
    monkeypatch.setattr(service.httpx, "AsyncClient", lambda **kwargs: real(transport=httpx.MockTransport(handler), **kwargs))
    service._status_lists.clear()
    return served


@pytest.fixture(autouse=True)
def ishare_mode(monkeypatch):
    monkeypatch.setattr(OnboardingSettings, "mode", "ishare")


@pytest.fixture
def default_mode(ishare_mode, monkeypatch):
    monkeypatch.setattr(OnboardingSettings, "mode", "default")


def test_real_list_has_the_revoked_bit_the_identity_hub_does_not_show():
    claims = service.json.loads(service.base64.urlsafe_b64decode(REAL_LIST.split(".")[1] + "=="))
    bits = decode_list(claims["credentialSubject"]["encodedList"])

    assert bit_is_set(bits, 6)
    assert not bit_is_set(bits, 127192)


def test_decode_list_inverts_encode_list():
    bits = decode_list(encode_list({0, 9, STATUS_LIST_SIZE - 1}))

    assert [i for i in range(STATUS_LIST_SIZE) if bit_is_set(bits, i)] == [0, 9, STATUS_LIST_SIZE - 1]


@pytest.mark.asyncio
async def test_a_set_bit_marks_the_credential_revoked_though_the_identity_hub_says_issued(issuer):
    revoked = await service.credential_row("TrustedParticipantCredential", entry("TrustedParticipantCredential", index=6), NOW)
    current = await service.credential_row("TrustedParticipantCredential", entry("TrustedParticipantCredential", index=127192), NOW)

    assert revoked["state"] == "revoked"
    assert current["state"] == "valid" and current["revocation_checked"]
    assert issuer.fetched == [LIST_URL]  # one fetch for both: the list is cached


@pytest.mark.asyncio
async def test_a_suspension_bit_marks_the_credential_suspended():
    row = await service.credential_row("TrustedParticipantCredential", entry("TrustedParticipantCredential", index=6, purpose="suspension"), NOW)

    assert row["state"] == "suspended"


@pytest.mark.asyncio
@pytest.mark.parametrize("url", ["https://evil.example/status-list/1", "http://vc-issuer.gdds.eu/status-list/1",
                                 "https://vc-issuer.gdds.eu.evil.example/status-list/1", "http://169.254.169.254/latest/meta-data"])
async def test_a_status_list_outside_the_issuers_origin_is_never_fetched(issuer, url):
    row = await service.credential_row("PartyIdCredential", entry("PartyIdCredential", index=1, list_url=url), NOW)

    assert issuer.fetched == []
    assert row["state"] == "valid" and row["revocation_checked"] is False


@pytest.mark.asyncio
async def test_an_unreadable_list_does_not_fail_the_row(issuer):
    issuer.status = 503

    row = await service.credential_row("PartyIdCredential", entry("PartyIdCredential", index=6), NOW)

    assert row["state"] == "valid" and row["revocation_checked"] is False


@pytest.mark.asyncio
async def test_expired_and_not_stored_credentials_are_labelled():
    expired = await service.credential_row("PartyIdCredential", entry("PartyIdCredential", expires="2026-12-01T00:00:00Z"), NOW)
    failed = await service.credential_row("PartyIdCredential", entry("PartyIdCredential", state=800), NOW)

    assert (expired["state"], failed["state"]) == ("expired", "not_stored")


def test_the_newest_credential_of_a_type_is_shown():
    old = entry("TrustedParticipantCredential", issued="2026-11-24T15:51:59Z", created_at=1795535519705)
    new = entry("TrustedParticipantCredential", issued="2026-12-18T12:13:49Z", created_at=1797596029461)
    other = entry("PartyIdCredential", issued="2026-12-01T00:00:00Z")

    groups = by_type([new, old, other, entry("MembershipCredential")], ["TrustedParticipantCredential", "PartyIdCredential"])

    assert groups["TrustedParticipantCredential"][0] is new
    assert set(groups) == {"TrustedParticipantCredential", "PartyIdCredential"}


@pytest.mark.asyncio
async def test_state_lists_the_four_managed_types_with_missing_ones_marked():
    connector = SimpleNamespace(is_virtual=False, participant_context_id="holder", did="did:web:ih.example:holder")
    held = [entry("TrustedParticipantCredential", index=127192)]

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=held)) as listing:
        result = await connector_credentials_service.state(connector, IdentityHubAccessRequest(identity_hub_identity_url="https://ih.example/api/identity", identity_hub_api_key="k"))

    assert [(r["type"], r["state"]) for r in result["credentials"]] == [
        ("TrustedParticipantCredential", "valid"), ("PartyIdCredential", "missing"),
        ("FrameworkComplianceCredential", "missing"), ("DataProcessorCredential", "missing")]
    listing.assert_awaited_once_with("holder", "https://ih.example/api/identity", "k")


def test_a_managed_connector_never_gets_the_hub_key_sent_to_an_address_the_user_chose():
    managed = SimpleNamespace(is_virtual=True)

    url, key = identity_hub_access(managed, IdentityHubAccessRequest(identity_hub_identity_url="https://attacker.example", identity_hub_api_key="x"))

    assert url == service.VCS.identity_hub_identity_url and key == service.VCS.identity_hub_api_key


def test_an_own_connector_needs_an_address_and_a_key():
    with pytest.raises(HTTPException) as error:
        identity_hub_access(SimpleNamespace(is_virtual=False), IdentityHubAccessRequest(identity_hub_identity_url="https://ih.example"))

    assert error.value.status_code == 422


def ih_response(status_code=200, json=None):
    return httpx.Response(status_code, json=json, request=httpx.Request("GET", "https://ih.example"))


OWN = IdentityHubAccessRequest(identity_hub_identity_url="https://ih.example/api/identity", identity_hub_api_key="k")
CONNECTOR = SimpleNamespace(id=uuid4(), is_virtual=False, participant_context_id="holder", did="did:web:ih.example:holder")


@pytest.mark.asyncio
async def test_ordering_requests_each_ishare_type_from_the_issuer_and_issues_the_data_processor_credential_itself():
    held = [entry("PartyIdCredential", id="urn:uuid:old-party-id")]
    body = OrderCredentialsRequest(credential_types=["PartyIdCredential", "TrustedParticipantCredential", "DataProcessorCredential"],
                                   claims=DataProcessorClaimsRequest(region="PL", purpose=RESEARCH), **OWN.model_dump())
    record = {"credential_metadata": {"raw_vc": "{}"}}

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=held)), \
            patch.object(service.vc_saver_service, "generate_and_store", AsyncMock(return_value=[record])) as generate, \
            patch.object(service.vc_saver_service, "push_to_identity_hub", AsyncMock()) as push, \
            patch.object(service, "_identity_hub", AsyncMock(return_value=ih_response(201))) as call:
        orders = await connector_credentials_service.order(CONNECTOR, SimpleNamespace(id=uuid4()), body)

    sent = [c.kwargs["json"] for c in call.await_args_list]
    assert [s["credentials"] for s in sent] == [
        [{"format": "VC2_0_JOSE", "type": "PartyIdCredential", "id": "https://schemas.ishare.eu/v3/party-id/schema.json"}],
        [{"format": "VC2_0_JOSE", "type": "TrustedParticipantCredential", "id": "https://schemas.ishare.eu/v3/trusted-participant/schema.json"}]]
    assert {s["issuerDid"] for s in sent} == {ISSUER}
    assert call.await_args_list[0].args[:2] == ("POST", "https://ih.example/api/identity/v1alpha/participants/holder/credentials/request")
    assert [(o["type"], o["outcome"]) for o in orders] == [("PartyIdCredential", "requested"), ("TrustedParticipantCredential", "requested"), ("DataProcessorCredential", "issued")]
    assert orders[0]["known_credential_ids"] == ["urn:uuid:old-party-id"] and orders[1]["known_credential_ids"] == []
    assert orders[0]["holder_pid"] == sent[0]["holderPid"]
    assert generate.await_args.args[2]["DataProcessorCredential"]["purpose"] == RESEARCH
    push.assert_awaited_once()


@pytest.mark.asyncio
async def test_the_default_profile_shows_the_hubs_two_participant_types(default_mode):
    held = [entry("MembershipCredential", issuer="did:web:hub"), entry("TrustedParticipantCredential"), entry("FederatedCatalogCredential")]

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=held)):
        result = await connector_credentials_service.state(CONNECTOR, OWN)

    assert [(r["type"], r["state"]) for r in result["credentials"]] == [("MembershipCredential", "valid"), ("DataProcessorCredential", "missing")]


@pytest.mark.asyncio
async def test_the_default_profile_issues_both_types_from_the_hub_and_asks_no_other_issuer(default_mode):
    participant = SimpleNamespace(id=uuid4(), name="PSNC", full_name="PSNC Poznan", VAT_number="PL1", email="a@example.com", created_at=NOW, location=None)
    body = OrderCredentialsRequest(credential_types=["MembershipCredential", "DataProcessorCredential"],
                                   claims=DataProcessorClaimsRequest(region="EU", purpose=RESEARCH), **OWN.model_dump())
    record = {"credential_metadata": {"raw_vc": "{}"}}

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=[])), \
            patch.object(service.vc_saver_service, "generate_and_store", AsyncMock(return_value=[record])) as generate, \
            patch.object(service.vc_saver_service, "push_to_identity_hub", AsyncMock()) as push, \
            patch.object(service, "_identity_hub", AsyncMock()) as call:
        orders = await connector_credentials_service.order(CONNECTOR, participant, body)

    assert [(o["type"], o["outcome"]) for o in orders] == [("MembershipCredential", "issued"), ("DataProcessorCredential", "issued")]
    claims = {t: c for issued in generate.await_args_list for t, c in issued.args[2].items()}
    assert claims["MembershipCredential"]["legalName"] == "PSNC Poznan" and claims["DataProcessorCredential"]["region"] == "EU"
    assert push.await_count == 2
    call.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("delete_status", [204, 500])
async def test_a_new_hub_credential_replaces_the_hubs_old_ones_and_leaves_other_issuers_alone(default_mode, delete_status):
    hub = service.VCS_SETTINGS.vc_issuer_did
    old, foreign, membership = entry("DataProcessorCredential", issuer=hub), entry("DataProcessorCredential"), entry("MembershipCredential", issuer=hub)
    body = OrderCredentialsRequest(credential_types=["DataProcessorCredential"], claims=DataProcessorClaimsRequest(region="PL", purpose=RESEARCH), **OWN.model_dump())

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=[old, foreign, membership])), \
            patch.object(service.vc_saver_service, "generate_and_store", AsyncMock(return_value=[{"credential_metadata": {"raw_vc": "{}"}}])), \
            patch.object(service.vc_saver_service, "push_to_identity_hub", AsyncMock()), \
            patch.object(service, "_identity_hub", AsyncMock(return_value=ih_response(delete_status))) as call:
        orders = await connector_credentials_service.order(CONNECTOR, SimpleNamespace(id=uuid4()), body)

    assert [c.args[:2] for c in call.await_args_list] == [("DELETE", f"https://ih.example/api/identity/v1alpha/participants/holder/credentials/{quote(old['id'], safe='')}")]
    assert orders == [{"type": "DataProcessorCredential", "outcome": "issued"}]


@pytest.mark.asyncio
async def test_the_old_credential_stays_when_the_new_one_cannot_be_stored(default_mode):
    held = [entry("DataProcessorCredential", issuer=service.VCS_SETTINGS.vc_issuer_did)]
    body = OrderCredentialsRequest(credential_types=["DataProcessorCredential"], claims=DataProcessorClaimsRequest(region="PL", purpose=RESEARCH), **OWN.model_dump())

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=held)), \
            patch.object(service.vc_saver_service, "generate_and_store", AsyncMock(return_value=[{"credential_metadata": {"raw_vc": "{}"}}])), \
            patch.object(service.vc_saver_service, "push_to_identity_hub", AsyncMock(side_effect=HTTPException(502, "down"))), \
            patch.object(service, "_identity_hub", AsyncMock()) as call:
        orders = await connector_credentials_service.order(CONNECTOR, SimpleNamespace(id=uuid4()), body)

    assert orders[0]["outcome"] == "failed"
    call.assert_not_awaited()


@pytest.mark.parametrize("mode, credential_type", [
    ("default", "TrustedParticipantCredential"), ("ishare", "MembershipCredential"),
    ("default", "FederatedCatalogCredential"), ("ishare", "FederatedCatalogCredential")])
@pytest.mark.asyncio
async def test_only_types_a_participant_can_hold_in_this_dataspace_can_be_ordered(monkeypatch, mode, credential_type):
    monkeypatch.setattr(OnboardingSettings, "mode", mode)

    with pytest.raises(HTTPException, match="Not used in this data space"):
        await connector_credentials_service.order(CONNECTOR, None, OrderCredentialsRequest(credential_types=[credential_type], **OWN.model_dump()))


@pytest.mark.parametrize("region, purpose", [("eu", RESEARCH), ("XX", RESEARCH), ("PL", "research"), ("PL", "https://w3id.org/dpv#EducationalTraining")])
def test_claims_outside_the_vocabulary_are_refused(region, purpose):
    with pytest.raises(ValueError):
        DataProcessorClaimsRequest(region=region, purpose=purpose)


@pytest.mark.asyncio
async def test_one_type_failing_does_not_stop_the_others():
    body = OrderCredentialsRequest(credential_types=["PartyIdCredential", "TrustedParticipantCredential"], **OWN.model_dump())

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=[])), \
            patch.object(service, "_identity_hub", AsyncMock(side_effect=[ih_response(500), ih_response(201)])):
        orders = await connector_credentials_service.order(CONNECTOR, SimpleNamespace(id=uuid4()), body)

    assert [o["outcome"] for o in orders] == ["failed", "requested"]


def test_a_data_processor_order_needs_its_claims():
    with pytest.raises(ValueError):
        OrderCredentialsRequest(credential_types=["DataProcessorCredential"])


async def outcome(held, request_state, known=("urn:uuid:old",), type="PartyIdCredential"):
    body = OrderStatusRequest(orders=[OrderedCredential(type=type, holder_pid="pid-1", known_credential_ids=list(known))], **OWN.model_dump())
    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=held)), \
            patch.object(service, "_identity_hub", AsyncMock(return_value=request_state)):
        return (await connector_credentials_service.order_status(CONNECTOR, body))[0]


@pytest.mark.asyncio
async def test_a_credential_that_was_not_held_before_the_order_means_issued_whatever_the_request_says():
    held = [entry("PartyIdCredential", id="urn:uuid:old"), entry("PartyIdCredential", id="urn:uuid:new", index=127192)]

    result = await outcome(held, ih_response(200, {"status": "REQUESTED"}))

    assert result["outcome"] == "issued" and result["credential_id"] == "urn:uuid:new" and result["state"] == "valid"


@pytest.mark.asyncio
async def test_a_request_that_ended_as_issued_without_a_new_credential_was_rejected():
    result = await outcome([entry("PartyIdCredential", id="urn:uuid:old")], ih_response(200, {"status": "ISSUED"}))

    assert result["outcome"] == "rejected" and result["reason"] is None


@pytest.mark.asyncio
async def test_a_recorded_rejection_carries_the_issuers_reason_and_the_did_for_the_satellite_admin():
    reason = "holder did:web:ih.example:holder is not in alsoKnownAs of any party"

    result = await outcome([], ih_response(200, {"status": "ERROR", "errorDetail": reason}))

    assert result["outcome"] == "rejected" and result["reason"] == reason
    assert result["also_known_as_missing"] and result["holder_did"] == CONNECTOR.did


@pytest.mark.asyncio
async def test_other_rejection_reasons_do_not_ask_for_the_did():
    result = await outcome([], ih_response(200, {"status": "ERROR", "errorDetail": "legalAdherence missing"}))

    assert result["outcome"] == "rejected" and not result["also_known_as_missing"]


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["REQUESTED", 300, "CREATED"])
async def test_a_request_still_with_the_issuer_is_pending(state):
    assert (await outcome([], ih_response(200, {"status": state})))["outcome"] == "pending"


@pytest.mark.asyncio
async def test_an_unknown_request_is_reported_not_raised():
    result = await outcome([], ih_response(404, {"message": "not found"}))

    assert result["outcome"] == "failed"

@pytest.mark.asyncio
async def test_state_keeps_the_older_credentials_of_a_type_newest_first_with_their_identity_hub_ids():
    connector = SimpleNamespace(is_virtual=False, participant_context_id="holder", did="did:web:ih.example:holder")
    old = entry("TrustedParticipantCredential", issued="2026-11-24T15:51:59Z", index=6)
    mid = entry("TrustedParticipantCredential", issued="2026-12-17T10:00:00Z", index=127192)
    new = entry("TrustedParticipantCredential", issued="2026-12-18T12:13:49Z", index=127192)

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=[mid, old, new])):
        result = await connector_credentials_service.state(connector, IdentityHubAccessRequest(identity_hub_identity_url="https://ih.example/api/identity", identity_hub_api_key="k"))

    row = result["credentials"][0]
    assert row["resource_id"] == new["id"] and row["issued_at"] == "2026-12-18T12:13:49Z"
    assert [(o["resource_id"], o["state"]) for o in row["older"]] == [(mid["id"], "valid"), (old["id"], "revoked")]
    assert result["credentials"][1]["older"] == []


@pytest.mark.asyncio
async def test_a_credential_of_the_connectors_own_context_is_deleted_through_the_identity_hub():
    connector = SimpleNamespace(is_virtual=False, participant_context_id="holder", did="did:web:ih.example:holder")
    old = entry("TrustedParticipantCredential", index=6)
    request = DeleteCredentialRequest(identity_hub_identity_url="https://ih.example/api/identity/", identity_hub_api_key="k", resource_id=old["id"])

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=[old])), \
            patch.object(service, "_identity_hub", AsyncMock(return_value=SimpleNamespace(status_code=204, text=""))) as call:
        result = await connector_credentials_service.delete(connector, request)

    assert result == {"deleted": old["id"]}
    call.assert_awaited_once_with("DELETE", f"https://ih.example/api/identity/v1alpha/participants/holder/credentials/{quote(old['id'], safe='')}", "k")


@pytest.mark.asyncio
@pytest.mark.parametrize("resource_id, held", [
    ("someone-elses-credential", [entry("TrustedParticipantCredential")]),
    ("../participants/other/credentials/x", [entry("TrustedParticipantCredential")]),
    ("ih-membership", [{**entry("MembershipCredential"), "id": "ih-membership"}]),
])
async def test_only_a_managed_credential_listed_in_the_connectors_context_can_be_deleted(resource_id, held):
    connector = SimpleNamespace(is_virtual=False, participant_context_id="holder", did="did:web:ih.example:holder")
    request = DeleteCredentialRequest(identity_hub_identity_url="https://ih.example/api/identity", identity_hub_api_key="k", resource_id=resource_id)

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=held)), \
            patch.object(service, "_identity_hub", AsyncMock()) as call:
        with pytest.raises(HTTPException) as refused:
            await connector_credentials_service.delete(connector, request)

    assert refused.value.status_code == 404
    call.assert_not_awaited()


@pytest.mark.asyncio
async def test_an_identity_hub_refusal_is_reported_not_swallowed():
    connector = SimpleNamespace(is_virtual=False, participant_context_id="holder", did="did:web:ih.example:holder")
    old = entry("TrustedParticipantCredential")
    request = DeleteCredentialRequest(identity_hub_identity_url="https://ih.example/api/identity", identity_hub_api_key="k", resource_id=old["id"])

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=[old])), \
            patch.object(service, "_identity_hub", AsyncMock(return_value=SimpleNamespace(status_code=403, text="no"))):
        with pytest.raises(HTTPException) as failed:
            await connector_credentials_service.delete(connector, request)

    assert failed.value.status_code == 502



# ----- routes -----

@pytest.fixture
def client():
    from api.main import app
    app.dependency_overrides[get_onboarding_participant] = lambda: SimpleNamespace(id=uuid4())
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize("mode, participant_types", [
    ("default", ["MembershipCredential", "DataProcessorCredential"]),
    ("ishare", ["TrustedParticipantCredential", "PartyIdCredential", "FrameworkComplianceCredential", "DataProcessorCredential"])])
def test_the_credentials_of_the_dataspace_are_public(monkeypatch, mode, participant_types):
    from api.main import app
    monkeypatch.setattr(OnboardingSettings, "mode", mode)

    body = TestClient(app).get("/api/v1/dataspace/credentials").json()

    assert body["profile"] == mode
    assert [c["type"] for c in body["credentials"] if "participant" in c["holders"]] == participant_types
    assert [c["type"] for c in body["credentials"] if "federated-catalog" in c["holders"]] == [participant_types[0], "DataProcessorCredential", "FederatedCatalogCredential"]
    assert {c["issuer"] for c in body["credentials"] if c["issued_by"] == "issuer"} <= {ISSUER}
    declared = next(c["claims"] for c in body["credentials"] if c["type"] == "DataProcessorCredential")
    assert {"EU", "PL"} <= set(declared["region"]) and RESEARCH in declared["purpose"]


EXTERNAL = {"type": "SoilCredential", "issuer": "did:web:soil.example", "schemaUrl": "https://soil.example/schema.json"}
HUB_DID = VerifiableCredentialsSettings.vc_issuer_did


def test_only_the_admin_changes_the_description_and_connectors_read_it():
    from api.main import app
    client = TestClient(app)
    url = "/api/v1/dataspace/credentials"
    body = {"dataspaceId": "https://ds.example/id", "catalogRole": " ", "credentials": [
        {"type": "DataProcessorCredential", "issuer": HUB_DID}, {"type": "MembershipCredential", "issuer": HUB_DID}, EXTERNAL]}

    assert client.put(url, json=body).status_code in (401, 403)
    assert client.delete(url).status_code in (401, 403)
    app.dependency_overrides[require_admin_token] = lambda: "token"
    try:
        assert client.put(url, json=body).status_code == 200
        public = client.get(url).json()
        assert public["default"] is False
        assert (public["dataspaceId"], public["catalogRole"]) == ("https://ds.example/id", None)
        assert public["trustedIssuers"] == [
            {"id": HUB_DID, "supportedTypes": ["DataProcessorCredential", "MembershipCredential"],
             "schemaUrls": {t: hub_schema_url(t) for t in ("DataProcessorCredential", "MembershipCredential")}},
            {"id": "did:web:soil.example", "supportedTypes": ["SoilCredential"], "schemaUrls": {"SoilCredential": EXTERNAL["schemaUrl"]}}]
        assert client.delete(url).json()["default"] is True
    finally:
        app.dependency_overrides.clear()


def test_the_schemas_describe_what_the_hub_issues():
    from api.main import app
    client = TestClient(app)
    participant = SimpleNamespace(name="PSNC", full_name="PSNC Poznan", VAT_number="PL1", email="a@b.pl", created_at=NOW,
                                  location=SimpleNamespace(country="PL"))
    issued = {MEMBERSHIP_CREDENTIAL: build_membership_claims(participant), DATAPROCESSOR_CREDENTIAL: build_dataprocessor_claims("PL", RESEARCH)}

    for credential_type, claims in issued.items():
        subject = client.get(f"/api/v1/schemas/{credential_type}").json()["properties"]["credentialSubject"]
        assert claims.keys() == subject["properties"].keys() - {"id"}
        assert set(subject["required"]) <= claims.keys() | {"id"}
        assert all(value in subject["properties"][name].get("enum", [value]) for name, value in claims.items())
    assert client.get("/api/v1/schemas/SoilCredential").status_code == 404


@pytest.mark.parametrize("credentials, reason", [
    ([], "at least 1"),
    ([EXTERNAL, EXTERNAL], "listed twice"),
    ([{**EXTERNAL, "schemaUrl": None}], "needs schemaUrl"),
    ([{**EXTERNAL, "issuer": "https://soil.example"}], "match pattern"),
    ([{**EXTERNAL, "holders": []}], "at least 1"),
    ([{"type": "FederatedCatalogCredential", "issuer": HUB_DID, "holders": ["participant", "federated-catalog"]}], "participants cannot hold"),
    ([{"type": "SoilCredential", "issuer": HUB_DID}], "does not issue")])
def test_a_description_nobody_could_follow_is_refused(credentials, reason):
    with pytest.raises(ValueError, match=reason):
        DataspaceDescription.model_validate({"credentials": credentials})


def test_a_description_saved_with_a_single_holder_is_still_read():
    description = DataspaceDescription.model_validate({"credentials": [
        {"type": "FederatedCatalogCredential", "issuer": HUB_DID, "holder": "federated-catalog"}, {**EXTERNAL, "holder": "participant"}]})

    assert [c.holders for c in description.credentials] == [["federated-catalog"], ["participant", "federated-catalog"]]


def test_the_hub_does_not_issue_what_the_admin_took_from_participants(client, stored, default_mode):
    """The way without Identity Hub access, where the portal's list is not the only guard."""
    stored.description = {"credentials": [{"type": "MembershipCredential", "issuer": HUB_DID, "holders": ["federated-catalog"]}]}
    participant = SimpleNamespace(id=uuid4(), name="PSNC", full_name="PSNC Poznan", VAT_number="PL1", email="a@b.pl", created_at=NOW, location=None)
    connector = SimpleNamespace(id=uuid4(), participant_id=participant.id, did="did:web:c", participant_context_id="c")
    client.app.dependency_overrides[get_onboarding_participant] = lambda: participant

    with patch("api.routers.vc.async_postgres_service.get_connector", AsyncMock(return_value=connector)):
        response = client.post("/api/v1/verifiable-credentials/request", json={"connector_id": str(connector.id), "credential_types": ["MembershipCredential"]})

    assert response.status_code == 422 and "does not issue MembershipCredential to a participant" in response.text


@pytest.mark.asyncio
async def test_a_credential_the_admin_added_is_ordered_from_its_issuer(stored):
    stored.description = {"credentials": [EXTERNAL]}
    body = OrderCredentialsRequest(credential_types=["SoilCredential"], **OWN.model_dump())

    with patch.object(service.vc_saver_service, "list_identity_hub_credentials", AsyncMock(return_value=[])), \
            patch.object(service, "_identity_hub", AsyncMock(return_value=ih_response(201))) as call:
        orders = await connector_credentials_service.order(CONNECTOR, SimpleNamespace(id=uuid4()), body)

    assert orders[0]["outcome"] == "requested"
    sent = call.await_args.kwargs["json"]
    assert sent["issuerDid"] == "did:web:soil.example"
    assert sent["credentials"] == [{"format": "VC2_0_JOSE", "type": "SoilCredential", "id": EXTERNAL["schemaUrl"]}]


@pytest.mark.parametrize("mode", ["default", "ishare"])
def test_a_connector_of_another_participant_is_not_found(client, monkeypatch, mode):
    monkeypatch.setattr(OnboardingSettings, "mode", mode)
    other = SimpleNamespace(id=uuid4(), participant_id=uuid4())
    with patch("api.routers.vc.async_postgres_service.get_connector", AsyncMock(return_value=other)):
        response = client.post(f"/api/v1/verifiable-credentials/connectors/{other.id}/credentials/state", json={})

    assert response.status_code == 404


def test_membership_credential_is_refused_on_the_ishare_profile(client):
    participant = SimpleNamespace(id=uuid4())
    connector = SimpleNamespace(id=uuid4(), participant_id=participant.id)
    client.app.dependency_overrides[get_onboarding_participant] = lambda: participant

    with patch("api.routers.vc.async_postgres_service.get_connector", AsyncMock(return_value=connector)):
        response = client.post("/api/v1/verifiable-credentials/request", json={"connector_id": str(connector.id), "credential_types": ["MembershipCredential"]})

    assert response.status_code == 422 and "iSHARE" in response.text


def test_deleting_a_credential_of_another_participants_connector_is_not_found(client):
    other = SimpleNamespace(id=uuid4(), participant_id=uuid4())
    with patch("api.routers.vc.async_postgres_service.get_connector", AsyncMock(return_value=other)):
        response = client.post(f"/api/v1/verifiable-credentials/connectors/{other.id}/credentials/delete", json={"resource_id": "x"})

    assert response.status_code == 404
