"""Credentials in the W3C VC Data Model 2.0, secured as JWTs with the header typ vc+jwt (core 10.3,
VC-JOSE-COSE). API v1 keeps its own Data Model 1.1 credentials (api.services.app.vc_generator_service)."""
import base64
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Protocol
from uuid import uuid4

from api.services.clients import vault_service
from api.v2.credentials import validation
from api.v2.credentials.dates import iso


@dataclass(frozen=True)
class SigningKey:
    version: int
    # The verification method in the issuer's DID document.
    kid: str


class Signer(Protocol):
    def current_key(self) -> SigningKey: ...

    def sign(self, data: bytes, key: SigningKey) -> bytes:
        """The raw Ed25519 signature of `data` (64 bytes)."""


class VaultTransitSigner:
    """An Ed25519 key of Vault's transit engine. Version N of the key is the verification method
    `<did>#key-N`, as the hub's DID document publishes it."""

    def __init__(self, did: str, key_name: str):
        self.did = did
        self.key_name = key_name

    def current_key(self) -> SigningKey:
        key = vault_service.transit.read_key(name=self.key_name, mount_point=vault_service.transit_mount)["data"]
        if key.get("type") != "ed25519":
            raise ValueError(f"The transit key {self.key_name} is {key.get('type')}, not ed25519.")
        version = int(key["latest_version"])
        return SigningKey(version=version, kid=f"{self.did}#key-{version}")

    def sign(self, data: bytes, key: SigningKey) -> bytes:
        # The version is passed so that a rotation between current_key() and sign() cannot make
        # the signature disagree with the kid.
        signature = vault_service.sign_data(self.key_name, data, key_version=key.version)
        return base64.b64decode(signature.split(":")[-1])


@dataclass(frozen=True)
class IssuedCredential:
    credential: dict
    jwt: str
    kid: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.jwt.encode("ascii")).hexdigest()


def build(
    *,
    credential_type: str,
    issuer_did: str,
    subject: dict,
    valid_from: datetime,
    valid_until: datetime,
    status: list[dict],
    credential_id: Optional[str] = None,
    also_types: tuple[str, ...] = (),
    schema_url: Optional[str] = None,
) -> dict:
    """An unsigned credential, checked against the schema of its type."""
    if valid_until <= valid_from:
        raise validation.InvalidCredential("A credential's validity ends after it begins (10.4).")
    credential = {
        "@context": validation.contexts(credential_type),
        "id": credential_id or f"urn:uuid:{uuid4()}",
        "type": ["VerifiableCredential", credential_type, *also_types],
        "issuer": issuer_did,
        "validFrom": iso(valid_from),
        "validUntil": iso(valid_until),
        "credentialStatus": status[0] if len(status) == 1 else status,
        "credentialSubject": subject,
    }
    if schema_url:
        credential["credentialSchema"] = {"id": schema_url, "type": "JsonSchema"}
    validation.validate(credential, credential_type)
    return credential


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _timestamp(value: str) -> int:
    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())


def sign_jwt(payload: dict, signer: Signer, *, typ: str, cty: Optional[str] = None) -> tuple[str, str]:
    """The compact JWS and the kid of the key that signed it."""
    key = signer.current_key()
    header = {"alg": "EdDSA", "typ": typ, **({"cty": cty} if cty else {}), "kid": key.kid}
    signing_input = f"{_b64url(json.dumps(header, separators=(',', ':')).encode())}.{_b64url(json.dumps(payload, separators=(',', ':')).encode())}"
    signature = signer.sign(signing_input.encode("ascii"), key)
    return f"{signing_input}.{_b64url(signature)}", key.kid


def _registered_claims(credential: dict, issued_at: datetime) -> dict:
    claims = {
        "iss": credential["issuer"],
        "sub": credential["credentialSubject"]["id"],
        "jti": credential["id"],
        "iat": int(issued_at.timestamp()),
        "nbf": _timestamp(credential["validFrom"]),
    }
    return {**claims, "exp": _timestamp(credential["validUntil"])} if "validUntil" in credential else claims


def sign(credential: dict, signer: Signer, issued_at: datetime) -> IssuedCredential:
    """The credential as a compact JWS. The payload is the credential itself, with the registered
    JWT claims that VC-JOSE-COSE permits set to the same values, for verifiers that read only those."""
    jwt, kid = sign_jwt({**credential, **_registered_claims(credential, issued_at)}, signer, typ="vc+jwt", cty="vc")
    return IssuedCredential(credential=credential, jwt=jwt, kid=kid)


def sign_enveloped(credential: dict, signer: Signer, issued_at: datetime) -> str:
    """The credential in the claim `vc`, where EDC 0.17 looks for a status list."""
    # EDC maps the issuer to an object with an id.
    vc = {**credential, "issuer": {"id": credential["issuer"]}}
    jwt, _ = sign_jwt({**_registered_claims(credential, issued_at), "vc": vc}, signer, typ="JWT")
    return jwt
