"""Stand-ins for what set-up and issuing need from outside the hub: keys, DIDs, wallets and connectors."""
import base64
import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from api.v2.credentials.vc_jwt import SigningKey
from api.v2.did import DidError
from api.v2.schemas import ConformanceCheck, ConformanceResult
from api.v2.services.catalogue import CatalogueError, CatalogueUnreachable
from api.v2.services.conformance import ConformanceUnavailable, Subject
from api.v2.services.hosting import HostedConnector, HostingUnavailable
from api.v2.wallets import DeliveryError, Parcel
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

DID = "did:web:connector.greenfields.example"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def payload_of(jwt: str) -> dict:
    return json.loads(b64url_decode(jwt.split(".")[1]))


def header_of(jwt: str) -> dict:
    return json.loads(b64url_decode(jwt.split(".")[0]))


class HolderKey:
    """A key of a participant's DID document."""

    def __init__(self, algorithm: str = "ES256"):
        self.algorithm = algorithm
        self.key = ec.generate_private_key(ec.SECP256R1()) if algorithm == "ES256" else Ed25519PrivateKey.generate()

    @property
    def jwk(self) -> dict:
        if self.algorithm == "EdDSA":
            return {"kty": "OKP", "crv": "Ed25519", "x": b64url(self.key.public_key().public_bytes_raw())}
        numbers = self.key.public_key().public_numbers()
        return {"kty": "EC", "crv": "P-256", "x": b64url(numbers.x.to_bytes(32, "big")), "y": b64url(numbers.y.to_bytes(32, "big"))}

    def document(self, did: str = DID, key_id: str = "#key-1", services: Optional[list] = None) -> dict:
        method = {"id": key_id, "type": "JsonWebKey2020", "controller": did, "publicKeyJwk": self.jwk}
        return {"id": did, "verificationMethod": [method], "authentication": [key_id], "service": services or []}

    def jws(self, payload: dict, kid: str = f"{DID}#key-1", **header) -> str:
        header = {"alg": self.algorithm, "kid": kid, **header}
        signing_input = f"{b64url(json.dumps(header).encode())}.{b64url(json.dumps(payload).encode())}"
        if self.algorithm == "EdDSA":
            signature = self.key.sign(signing_input.encode())
        else:
            r, s = decode_dss_signature(self.key.sign(signing_input.encode(), ec.ECDSA(hashes.SHA256())))
            signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        return f"{signing_input}.{b64url(signature)}"


class HubSigner:
    """Signs for one of the hub's identities as Vault would."""

    def __init__(self, did: str):
        self.did = did
        self.key = Ed25519PrivateKey.generate()
        self.down = False

    def current_key(self) -> SigningKey:
        if self.down:
            raise ConnectionError("Vault is sealed")
        return SigningKey(version=1, kid=f"{self.did}#key-1")

    def sign(self, data: bytes, key: SigningKey) -> bytes:
        return self.key.sign(data)

    def verify(self, jwt: str) -> dict:
        signing_input, signature = jwt.rsplit(".", 1)
        assert header_of(jwt)["kid"] == f"{self.did}#key-1"
        self.key.public_key().verify(b64url_decode(signature), signing_input.encode())
        return payload_of(jwt)


class FakeResolver:
    def __init__(self):
        self.documents: dict[str, dict] = {}

    async def resolve(self, did: str) -> dict:
        if did not in self.documents:
            raise DidError(f"The DID document of {did} cannot be read: No answer.")
        return self.documents[did]


class FakeWallets:
    """A hosted wallet stores at once; any other one has to request the credential first."""

    def __init__(self):
        self.offered: list[Parcel] = []
        self.stored: list[Parcel] = []
        self.down = False

    async def deliver(self, parcel: Parcel) -> bool:
        if self.down:
            raise DeliveryError("connection refused")
        if parcel.hosted or parcel.holder_pid:
            self.stored.append(parcel)
            return True
        self.offered.append(parcel)
        return False


class FakeHosting:
    def __init__(self):
        self.created: list[str] = []
        self.removed: list[str] = []
        self.down = False

    def did_of(self, name: str, number: int) -> str:
        return f"did:web:hosting.example:tenant-{number}"

    async def provision(self, name: str, number: int) -> HostedConnector:
        if self.down:
            raise HostingUnavailable("connection refused")
        tenant = f"tenant-{number}"
        self.created.append(tenant)
        return HostedConnector(
            did=self.did_of(name, number),
            dsp_endpoint=f"https://hosting.example/api/dsp/{tenant}",
            credential_service=f"https://hosting.example/api/credentials/v1/participants/{tenant}",
            username=tenant,
            temporary_password="Temporary-2",
            dashboard_url="https://dashboard.example",
        )

    async def remove(self, connector: HostedConnector) -> None:
        self.removed.append(connector.username)


class FakeCatalogue:
    def __init__(self):
        self.entries: dict[str, str] = {}
        self.down = False
        self.keeps: set[str] = set()
        self.finds_them_itself = False

    def follows_the_hub(self) -> bool:
        return not self.finds_them_itself

    async def register(self, did: str, dsp_endpoint: str) -> None:
        if self.down:
            raise CatalogueUnreachable("connection refused")
        self.entries[did] = dsp_endpoint

    async def remove(self, did: str) -> None:
        if self.down:
            raise CatalogueUnreachable("connection refused")
        if did in self.keeps:
            raise CatalogueError("HTTP 500")
        self.entries.pop(did, None)


class FakeTester:
    def __init__(self):
        self.subjects: list[Subject] = []
        self.failing: Optional[str] = None
        self.down = False

    async def run(self, subject: Subject) -> ConformanceResult:
        if self.down:
            raise ConformanceUnavailable("not configured")
        self.subjects.append(subject)
        checks = [
            ConformanceCheck(id=i, passed=i != self.failing, detail=f"{i} {'failed' if i == self.failing else 'passed'}.")
            for i in ("didResolves", "walletPresents", "catalogueAnswers", "unauthenticatedRejected")
        ]
        return ConformanceResult(ran_at=datetime.now(timezone.utc), passed=self.failing is None, checks=checks)


def in_minutes(minutes: int) -> int:
    return int((datetime.now(timezone.utc) + timedelta(minutes=minutes)).timestamp())
