"""DIDs of participants (core 9.1): resolution of did:web and proof of possession of a listed key."""
import base64
import json
import re
from dataclasses import dataclass
from typing import Optional, Protocol
from urllib.parse import unquote

from api.v2 import outbound
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature


# Percent-encoding is limited to the port, so that a DID cannot smuggle a query or a path of its own.
_DID_WEB = re.compile(r"did:web:[A-Za-z0-9.-]+(%3[Aa][0-9]{1,5})?(:[A-Za-z0-9_~-][A-Za-z0-9._~-]*)*")


class DidError(Exception):
    """The DID cannot be used; the message is fit for the portal."""


class InvalidJws(Exception):
    """The signature proves nothing; the message is fit for the portal."""


class DidResolver(Protocol):
    async def resolve(self, did: str) -> dict:
        """The DID document. Raises DidError."""


def method(did: str) -> Optional[str]:
    parts = did.split(":", 2)
    return parts[1] if len(parts) == 3 and parts[0] == "did" and parts[1] and parts[2] else None


def is_well_formed(did: str) -> bool:
    return bool(_DID_WEB.fullmatch(did)) if method(did) == "web" else method(did) is not None


def web_document_url(did: str, scheme: str = "https") -> str:
    """https://w3c-ccg.github.io/did-method-web/: colons separate path segments, %3A marks a port."""
    host, *path = did.removeprefix("did:web:").split(":")
    segments = "/".join(path) if path else ".well-known"
    return f"{scheme}://{unquote(host)}/{segments}/did.json"


class WebDidResolver:
    async def resolve(self, did: str) -> dict:
        if method(did) != "web":
            raise DidError(f"The hub resolves did:web only, not {did}.")
        if not is_well_formed(did):
            raise DidError(f"{did} is not a valid did:web.")
        try:
            document = await self._fetch(did)
        except outbound.OutboundError as e:
            raise DidError(f"The DID document of {did} cannot be read: {e}") from e
        if not isinstance(document, dict) or document.get("id") != did:
            raise DidError(f"The document found for {did} belongs to another DID.")
        return document

    async def _fetch(self, did: str) -> object:
        try:
            return await outbound.get_json(web_document_url(did))
        except outbound.OutboundError:
            if not outbound.PtfSettings.allow_insecure_endpoints:
                raise
            return await outbound.get_json(web_document_url(did, "http"))


def _absolute(did: str, reference: str) -> str:
    return reference if reference.startswith("did:") else f"{did}#{reference.removeprefix('#')}"


def verification_methods(document: dict) -> list[dict]:
    methods = document.get("verificationMethod")
    return [m for m in methods if isinstance(m, dict)] if isinstance(methods, list) else []


def service_endpoints(document: dict, service_type: str) -> list[str]:
    services = document.get("service")
    return [
        s["serviceEndpoint"]
        for s in (services if isinstance(services, list) else [])
        if isinstance(s, dict) and s.get("type") == service_type and isinstance(s.get("serviceEndpoint"), str)
    ]


def _decode(part: str) -> bytes:
    return base64.b64decode(part + "=" * (-len(part) % 4), altchars=b"-_", validate=True)


@dataclass(frozen=True)
class Jws:
    header: dict
    payload: dict
    signing_input: bytes
    signature: bytes

    @classmethod
    def parse(cls, compact: str) -> "Jws":
        try:
            header, payload, signature = compact.strip().split(".")
            parsed = cls(json.loads(_decode(header)), json.loads(_decode(payload)), f"{header}.{payload}".encode("ascii"), _decode(signature))
        except (ValueError, RecursionError) as e:
            raise InvalidJws("The proof must be a compact JWS (header.payload.signature).") from e
        if not isinstance(parsed.header, dict) or not isinstance(parsed.payload, dict):
            raise InvalidJws("The proof must be a compact JWS (header.payload.signature).")
        return parsed


def _verify(jwk: dict, algorithm: str, data: bytes, signature: bytes) -> bool:
    """Ed25519 and P-256 only, the algorithms that core 9.4 allows for new keys."""
    try:
        if algorithm == "EdDSA" and jwk.get("kty") == "OKP" and jwk.get("crv") == "Ed25519":
            Ed25519PublicKey.from_public_bytes(_decode(jwk["x"])).verify(signature, data)
            return True
        if algorithm == "ES256" and jwk.get("kty") == "EC" and jwk.get("crv") == "P-256" and len(signature) == 64:
            x, y = (int.from_bytes(_decode(jwk[c]), "big") for c in ("x", "y"))
            r, s = int.from_bytes(signature[:32], "big"), int.from_bytes(signature[32:], "big")
            ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key().verify(encode_dss_signature(r, s), data, ec.ECDSA(hashes.SHA256()))
            return True
    except (InvalidSignature, KeyError, TypeError, ValueError):
        return False
    return False


def verify_signed_by(jws: Jws, did: str, document: dict) -> None:
    """Checks that a key listed in the DID document signed the JWS."""
    algorithm, kid = jws.header.get("alg"), jws.header.get("kid")
    if algorithm not in ("EdDSA", "ES256"):
        raise InvalidJws("The proof must be signed with EdDSA (Ed25519) or ES256 (P-256) (9.4).")
    if not isinstance(kid, str) or not kid:
        raise InvalidJws("The header must name the signing key of the DID document in kid.")
    listed = next((m for m in verification_methods(document) if _absolute(did, str(m.get("id"))) == _absolute(did, kid)), None)
    if listed is None:
        raise InvalidJws(f"The DID document of {did} does not list the key {kid}.")
    jwk = listed.get("publicKeyJwk")
    if not isinstance(jwk, dict) or not _verify(jwk, algorithm, jws.signing_input, jws.signature):
        raise InvalidJws(f"The signature does not match the key {kid} of the DID document.")


web_resolver: DidResolver = WebDidResolver()


def get_did_resolver() -> DidResolver:
    return web_resolver
