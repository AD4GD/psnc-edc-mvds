"""The verifier's side of PTF: the hub's API v2, did:web resolution, signed credentials and status lists."""

import base64
import gzip
import time
from urllib.parse import unquote

import jwt
import requests

from dataspace_client import DataspaceError, Participant, as_list, offer_in, with_dsp_version

VC_JWT = "application/vc+jwt"
ALLOWED_CURVES = ("Ed25519", "P-256")  # 9.4
MIN_STATUS_LIST_BITS = 131072  # Bitstring Status List, which also hides whose status is looked up


class FrameworkGap(AssertionError):
    """A known gap was observed, as opposed to a check that could not run."""


class Account:
    """A user of the portal: a bearer token as it is, or a password login."""

    def __init__(self, name: str, config: dict):
        self.name = name
        self._config = config
        self._token = config.get("access_token")
        self._expires = float("inf") if self._token else 0.0

    def headers(self) -> dict:
        if time.time() > self._expires:
            c = self._config
            r = requests.post(c["url"], timeout=15, data={
                "grant_type": "password", "client_id": c["client_id"], "username": c["username"], "password": c["password"]})
            if not r.ok:
                raise DataspaceError(f"{self.name}: sign-in failed: HTTP {r.status_code} {r.text[:300]}")
            self._token, self._expires = r.json()["access_token"], time.time() + r.json().get("expires_in", 60) - 20
        return {"Authorization": f"Bearer {self._token}"}


class Hub:
    def __init__(self, url: str):
        self.url = f"{url.rstrip('/')}/api/v2"

    def request(self, method: str, path: str, account: Account = None, headers: dict = None, **kwargs) -> requests.Response:
        headers = {**(headers or {}), **(account.headers() if account else {})}
        return requests.request(method, f"{self.url}{path}", headers=headers, timeout=120, **kwargs)

    def call(self, method: str, path: str, account: Account = None, body: dict = None):
        r = self.request(method, path, account, json=body)
        if not r.ok:
            raise DataspaceError(f"{account.name if account else 'anonymous'}: {method} {path} -> HTTP {r.status_code}: {r.text[:500]}")
        return r.json()

    def get(self, path: str, account: Account = None):
        return self.call("GET", path, account)

    def all(self, path: str, account: Account = None) -> list:
        items, separator = [], "&" if "?" in path else "?"
        while True:
            page = self.get(f"{path}{separator}offset={len(items)}&limit=100", account)
            items += page["items"]
            if not page["items"] or len(items) >= page["total"]:
                return items


class DidWeb:
    """did:web over HTTPS; http only where the configuration says so, for a local stack."""

    def __init__(self, scheme: str = "https"):
        self.scheme = scheme

    def resolve(self, did: str) -> dict:
        assert did.startswith("did:web:"), f"{did} is not a did:web"
        host, *path = did.removeprefix("did:web:").split(":")
        r = requests.get(f"{self.scheme}://{unquote(host)}/{'/'.join(path) or '.well-known'}/did.json", timeout=15)
        assert r.status_code == 200, f"{r.url} -> HTTP {r.status_code}"
        document = r.json()
        assert document["id"] == did, f"{r.url} is the document of {document['id']}"
        return document

    def verify(self, compact: str) -> dict:
        """The payload of a credential secured as VC-JOSE-COSE prescribes, signed by its issuer (10.3)."""
        header = jwt.get_unverified_header(compact)
        assert header.get("typ") == "vc+jwt", f"typ is {header.get('typ')}"
        issuer = jwt.decode(compact, options={"verify_signature": False})["issuer"]
        did, _, fragment = header["kid"].partition("#")
        assert did in ("", issuer), f"signed with a key of {did}, issued by {issuer}"
        keys = {m["id"].rpartition("#")[2]: m["publicKeyJwk"] for m in self.resolve(issuer)["verificationMethod"]}
        assert fragment in keys, f"{issuer} does not list the key {header['kid']}"
        return jwt.decode(compact, jwt.PyJWK(keys[fragment], algorithm=header["alg"]).key, algorithms=["EdDSA", "ES256"])


def signing_keys(document: dict) -> list:
    return [m.get("publicKeyJwk") or {} for m in as_list(document.get("verificationMethod"))]


def services(document: dict, service_type: str) -> list:
    return [s["serviceEndpoint"] for s in as_list(document.get("service")) if s.get("type") == service_type]


def status_bits(status_list: dict) -> bytes:
    encoded = status_list["credentialSubject"]["encodedList"]
    assert encoded.startswith("u"), "encodedList is not multibase base64url"
    return gzip.decompress(base64.urlsafe_b64decode(encoded[1:] + "=" * (-len(encoded[1:]) % 4)))


def is_set(bits: bytes, index: int) -> bool:
    return bool(bits[index // 8] & (0x80 >> index % 8))


def direct_offer(consumer: Participant, target: dict) -> dict | None:
    """The offer as its provider's connector shows it to the consumer, or None if it hides it."""
    catalog = {"originator": target["counter_party_address"], "dspace:participantId": target["provider_id"], **consumer.catalog(target)}
    return offer_in([catalog], target["asset_id"])


def catalogue_status(consumer: Participant, target: dict) -> int:
    """HTTP status of the consumer's catalogue request; the consumer's connector passes the provider's refusal on."""
    body = {"@context": ["https://w3id.org/edc/connector/management/v2"], "@type": "CatalogRequest", "protocol": "dataspace-protocol-http:2025-1",
            "counterPartyAddress": target["counter_party_address"], "counterPartyId": target["provider_id"]}
    return requests.post(f"{consumer.management}/catalog/request", headers=consumer._headers(), json=body, timeout=60).status_code


def unauthenticated_catalogue_status(dsp_endpoint: str) -> int:
    message = {"@context": ["https://w3id.org/dspace/2025/1/context.jsonld"], "@type": "CatalogRequestMessage"}
    return requests.post(f"{with_dsp_version(dsp_endpoint)}/catalog/request", json=message, timeout=30, allow_redirects=False).status_code
