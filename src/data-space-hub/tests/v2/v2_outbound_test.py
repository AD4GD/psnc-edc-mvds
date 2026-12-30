"""What the hub calls outside itself: guarded requests, did:web, wallets, hosting and the conformance test."""
import base64
import json

import httpx
import pytest
from api.core.settings import PtfSettings, VirtualConnectorSettings
from api.services.clients import vault_service, virtual_connector_service
from api.v2 import did, outbound, wallets
from api.v2.identities import Identity, issuer_service
from api.v2.services import conformance, hosting

from .fakes import DID, FakeResolver, HolderKey, HubSigner

PUBLIC = "93.184.215.14"
DSP = "https://connector.greenfields.example/api/dsp"
WALLET = "https://connector.greenfields.example/api/credentials/v1/participants/greenfields"


@pytest.fixture
def addresses(monkeypatch):
    found = {}

    async def resolve(host, port):
        return found.get(host, [PUBLIC])

    monkeypatch.setattr(outbound, "resolve", resolve)
    return found


# ── Guarded requests ──────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.8", "169.254.169.254", "100.64.0.1", "::1", "fd00::1", "::ffff:10.0.0.8", "0.0.0.0", "224.0.0.1"])
async def test_an_internal_address_is_never_contacted(addresses, httpx_mock, address):
    addresses["connector.example"] = [PUBLIC, address]

    with pytest.raises(outbound.OutboundError, match="no public address"):
        await outbound.request("GET", "https://connector.example/did.json")

    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_the_checked_address_is_the_one_contacted(addresses, httpx_mock):
    httpx_mock.add_response(json={"id": "x"})

    assert await outbound.get_json("https://connector.example:8443/did.json") == {"id": "x"}

    [request] = httpx_mock.get_requests()
    assert request.url.host == PUBLIC and request.url.port == 8443
    assert request.headers["host"] == "connector.example:8443"
    assert request.extensions["sni_hostname"] == "connector.example"


@pytest.mark.asyncio
async def test_plain_http_redirects_and_long_answers_are_refused(addresses, httpx_mock):
    with pytest.raises(outbound.OutboundError, match="HTTPS"):
        await outbound.request("GET", "http://connector.example/did.json")
    httpx_mock.add_response(status_code=302, headers={"Location": "https://10.0.0.8/"})
    with pytest.raises(outbound.OutboundError, match="answered 302"):
        await outbound.get_json("https://connector.example/did.json")
    httpx_mock.add_response(content=b"x" * (outbound.MAX_BYTES + 1))
    with pytest.raises(outbound.OutboundError, match="too long"):
        await outbound.get_json("https://connector.example/did.json")


@pytest.mark.asyncio
async def test_a_did_document_is_found_where_did_web_puts_it(addresses, httpx_mock):
    assert did.web_document_url("did:web:a.example") == "https://a.example/.well-known/did.json"
    assert did.web_document_url("did:web:a.example%3A8443:org:unit") == "https://a.example:8443/org/unit/did.json"
    httpx_mock.add_response(json={"id": "did:web:other.example"})
    with pytest.raises(did.DidError, match="belongs to another DID"):
        await did.WebDidResolver().resolve("did:web:a.example")


# ── Wallets ───────────────────────────────────────────────────────


def parcel(**change) -> wallets.Parcel:
    values = {
        "credential_id": "0b9c1c0e-5d0b-4a27-8b5b-3f8f7d1f4b11", "type": "MembershipCredential", "jwt": "a.b.c", "claims": {"id": DID, "country": "PL"},
        "issuer_did": issuer_service().did, "valid_from": "2027-01-01T00:00:00Z", "valid_until": "2028-01-01T00:00:00Z",
        "holder_did": DID, "hosted": False, "credential_service": WALLET, "holder_pid": None, **change,
    }
    return wallets.Parcel(**values)


@pytest.fixture
def signer(monkeypatch):
    signer = HubSigner(issuer_service().did)
    monkeypatch.setattr(Identity, "signer", property(lambda self: signer))
    return signer


@pytest.mark.asyncio
async def test_a_wallet_is_offered_a_credential_before_it_is_sent(addresses, httpx_mock, signer):
    httpx_mock.add_response(status_code=200, is_reusable=True)

    assert await wallets.IdentityHubWallets().deliver(parcel()) is False
    assert await wallets.IdentityHubWallets().deliver(parcel(holder_pid="request-1")) is True

    offer, message = httpx_mock.get_requests()
    assert (offer.url.path.rsplit("/", 1)[1], message.url.path.rsplit("/", 1)[1]) == ("offers", "credentials")
    assert json.loads(offer.content)["credentials"][0]["credentialType"] == "MembershipCredential"
    body = json.loads(message.content)
    assert (body["holderPid"], body["status"]) == ("request-1", "ISSUED")
    assert body["credentials"] == [{"credentialType": "MembershipCredential", "format": "VC2_0_JOSE", "payload": "a.b.c"}]
    claims = signer.verify(message.headers["authorization"].removeprefix("Bearer "))
    assert claims["iss"] == claims["sub"] == issuer_service().did and claims["aud"] == DID


@pytest.mark.asyncio
async def test_a_refusal_is_an_error_unless_the_wallet_holds_the_credential(addresses, httpx_mock, signer):
    httpx_mock.add_response(status_code=401)
    with pytest.raises(wallets.DeliveryError, match="401"):
        await wallets.IdentityHubWallets().deliver(parcel())
    httpx_mock.add_response(status_code=409, is_reusable=True)
    assert await wallets.IdentityHubWallets().deliver(parcel(holder_pid="request-1")) is True
    assert await wallets.IdentityHubWallets().deliver(parcel(hosted=True, holder_did="did:web:hosting.example:tenant-7")) is True
    [hosted] = [r for r in httpx_mock.get_requests() if "/v1alpha/" in r.url.path]
    manifest = json.loads(hosted.content)
    assert manifest["participantContextId"] == "tenant-7" and manifest["verifiableCredentialContainer"]["rawVc"] == "a.b.c"
    assert manifest["verifiableCredentialContainer"]["credential"]["credentialSubject"] == [{"id": "did:web:hosting.example:tenant-7", "country": "PL"}]


def test_a_request_is_read_in_the_expanded_form_of_identity_hub_and_in_the_compact_one():
    dcp = "https://w3id.org/dspace-dcp/v1.0/"
    expanded = {
        "@type": f"{dcp}CredentialRequestMessage",
        f"{dcp}credentials": [{"@type": "@json", "@value": [{"id": "c-1"}, {"id": None}]}],
        f"{dcp}holderPid": {"@id": "request-1"},
    }

    assert wallets.read_request(expanded) == ("request-1", ["c-1"])
    assert wallets.read_request({"holderPid": "request-1", "credentials": [{"id": "c-1"}]}) == ("request-1", ["c-1"])
    assert wallets.read_request({"holderPid": 7}) == (None, [])


# ── Hosting ───────────────────────────────────────────────────────


@pytest.mark.parametrize("name, expected", [
    ("Green Fields Sp. z o.o.", "green-fields-sp-z-o-o-7"),
    ("Zakład Łąkarski Żółć", "zaklad-lakarski-zolc-7"),
    ("日本", "participant-7"),
    ("x" * 90, f"{'x' * 40}-7"),
])
def test_a_tenant_is_named_after_the_organisation_and_the_application(name, expected):
    assert hosting.context_id(name, 7) == expected


@pytest.mark.asyncio
async def test_each_tenant_has_a_key_pair_of_its_own_and_a_failure_leaves_nothing(monkeypatch):
    calls = []

    def record(name, result=None, fails=False):
        async def call(*args, **_):
            calls.append((name, args))
            if fails:
                raise RuntimeError("Identity Hub is down")
            return result
        return call

    async def no_connector(_):
        return None

    monkeypatch.setattr(hosting.async_postgres_service, "get_connector_by_did", no_connector)
    monkeypatch.setattr(hosting.keycloak_service, "get_user_by_username", lambda *_, **__: None)
    monkeypatch.setattr(hosting.keycloak_service, "create_connector_user", lambda *_, **__: ("kc-1", "Temporary-3"))
    for name in ("create_participant_context", "provision_keys", "set_config", "create_ih_participant_context",
                 "delete_ih_participant_context", "delete_keys", "delete_participant_context"):
        monkeypatch.setattr(virtual_connector_service, name, record(name))
    monkeypatch.setattr(virtual_connector_service, "get_management_token", record("token", "t"))

    connector = await hosting.VirtualConnectorHosting().provision("Green Fields", 7)
    second = await hosting.VirtualConnectorHosting().provision("Blue Fields", 8)

    assert connector.did == f"{VirtualConnectorSettings.did_prefix}green-fields-7" and second.did.endswith("blue-fields-8")
    keys = [args for name, args in calls if name == "provision_keys"]
    published = [args[3] for name, args in calls if name == "create_ih_participant_context"]
    assert [k[1] for k in keys] == published and len(set(published)) == 2
    assert all("BEGIN PRIVATE KEY" in k[2] for k in keys)

    calls.clear()
    monkeypatch.setattr(virtual_connector_service, "create_ih_participant_context", record("create_ih_participant_context", fails=True))
    with pytest.raises(hosting.HostingUnavailable, match="Identity Hub is down"):
        await hosting.VirtualConnectorHosting().provision("Green Fields", 7)
    assert [name for name, _ in calls][-3:] == ["delete_ih_participant_context", "delete_keys", "delete_participant_context"]

    async def v1_connector(_):
        return object()

    calls.clear()
    monkeypatch.setattr(hosting.async_postgres_service, "get_connector_by_did", v1_connector)
    with pytest.raises(hosting.HostingUnavailable, match="API v1"):
        await hosting.VirtualConnectorHosting().provision("Green Fields", 7)
    assert calls == []


# ── Conformance test ──────────────────────────────────────────────


class Connectors:
    """The participant's connector and the management API of the hosted connector."""

    def __init__(self):
        self.unauthenticated = 401
        self.catalogue = 200
        self.negotiations = [{"state": "FINALIZED", "createdAt": 4102444800000}]
        self.requests = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if "/v5beta/" not in path:
            return httpx.Response(self.unauthenticated)
        if path.endswith("/catalog/request"):
            offer = {"@id": "offer-1", "@type": "Offer", "odrl:permission": {"odrl:action": {"@id": "odrl:use"}}}
            return httpx.Response(self.catalogue, json={"dcat:dataset": {"@id": "test-asset", "odrl:hasPolicy": offer}})
        if path.endswith("/contractnegotiations/request"):
            return httpx.Response(200, json=self.negotiations)
        self.negotiations = [{"edc:state": "FINALIZED", "edc:createdAt": 4102444800000}]
        return httpx.Response(200, json={"@id": "negotiation-1"})


@pytest.fixture
def connectors(addresses, httpx_mock, monkeypatch):
    connectors = Connectors()
    httpx_mock.add_callback(connectors, is_reusable=True, is_optional=True)

    async def token(username, password):
        assert (username, password) == ("conformance", "secret")
        return "service-token"

    monkeypatch.setattr(virtual_connector_service, "get_management_token", token)
    for name, value in (("participant_context", "conformance-valid"), ("username", "conformance"), ("password", "secret")):
        monkeypatch.setattr(PtfSettings, f"conformance_{name}", value)
    return connectors


def tester(key: HolderKey, wallet: str = WALLET) -> conformance.HostedConnectorTester:
    resolver = FakeResolver()
    resolver.documents[DID] = key.document(services=[{"id": "w", "type": "CredentialService", "serviceEndpoint": wallet}])
    return conformance.HostedConnectorTester(resolver)


def failed(result) -> dict[str, str]:
    return {c.id: c.detail for c in result.checks if not c.passed}


@pytest.mark.asyncio
async def test_a_working_connector_passes(connectors):
    result = await tester(HolderKey()).run(conformance.Subject(DID, DSP, WALLET, hosted=False))

    assert result.passed and [c.id for c in result.checks] == ["didResolves", "walletPresents", "catalogueAnswers", "unauthenticatedRejected"]
    direct = next(r for r in connectors.requests if "/v5beta/" not in r.url.path)
    assert direct.url.path == "/api/dsp/2025-1/catalog/request" and "authorization" not in direct.headers


@pytest.mark.asyncio
async def test_each_failure_names_its_check(connectors):
    connectors.unauthenticated, connectors.catalogue, connectors.negotiations = 200, 502, [{"state": "FINALIZED", "createdAt": 1}, {"state": "TERMINATED"}]

    result = await tester(HolderKey(), wallet="https://other.example").run(conformance.Subject(DID, DSP, WALLET, hosted=False))

    details = failed(result)
    assert set(details) == {"didResolves", "walletPresents", "catalogueAnswers", "unauthenticatedRejected"}
    assert "instead of 401" in details["unauthenticatedRejected"]
    assert "conformance-valid" in details["walletPresents"] and "run the test again" in details["walletPresents"]


@pytest.mark.asyncio
async def test_the_hub_negotiates_for_a_hosted_participant(connectors):
    connectors.negotiations = []

    result = await tester(HolderKey()).run(conformance.Subject(DID, DSP, WALLET, hosted=True))

    assert result.passed
    request = json.loads(next(r for r in connectors.requests if r.url.path.endswith("/contractnegotiations")).content)
    assert request["policy"]["@id"] == "offer-1" and request["policy"]["target"] == "test-asset"
    assert request["policy"]["permission"] == [{"action": "use"}]


@pytest.mark.asyncio
@pytest.mark.parametrize("missing", ["participant_context", "username", "password"])
async def test_without_a_test_participant_the_test_is_unavailable_rather_than_passed(connectors, monkeypatch, missing):
    monkeypatch.setattr(PtfSettings, f"conformance_{missing}", None)

    with pytest.raises(conformance.ConformanceUnavailable):
        await tester(HolderKey()).run(conformance.Subject(DID, DSP, WALLET, hosted=False))


# ── The hub's own DID documents ───────────────────────────────────


@pytest.mark.asyncio
async def test_the_hub_publishes_both_of_its_dids(api, monkeypatch):
    key = HolderKey("EdDSA")
    raw = key.key.public_key().public_bytes_raw()
    class Transit:
        def read_key(self, name, mount_point):
            return {"data": {"type": "ed25519", "latest_version": 1, "keys": {"1": {"public_key": base64.b64encode(raw).decode()}}}}

    monkeypatch.setattr(type(vault_service), "transit", property(lambda self: Transit()), raising=False)
    issuer = (await api.client.get("/.well-known/did.json")).json()
    authority = (await api.client.get("/governance/did.json")).json()

    assert issuer["id"] == issuer_service().did and authority["id"] == f"{issuer_service().did}:governance"
    [service] = issuer["service"]
    assert service["type"] == "IssuerService" and service["serviceEndpoint"].endswith("/api/v2/dcp")
    assert did.service_endpoints(authority, "IssuerService") == []
    assert issuer["assertionMethod"] == issuer["authentication"]
    assert did.verification_methods(authority)[0]["publicKeyJwk"]["x"] == key.jwk["x"]
