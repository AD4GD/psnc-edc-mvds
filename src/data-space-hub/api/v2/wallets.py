"""Delivery of credentials into the holders' wallets (core 3.3 step 5, 10.4).

The wallet of a hosted participant is a tenant of the data space's Identity Hub, which takes the
credential through its Identity API. Any other wallet follows the issuance flow of the Decentralized
Claims Protocol: the hub offers the credential, the wallet requests it at the hub's issuer service
(api.v2.routers.dcp), and the hub then sends it to the wallet's storage API.
"""
import asyncio
from dataclasses import dataclass
from typing import Optional, Protocol
from uuid import uuid4

import httpx
from api.core.identifiers import derive_participant_context_id
from api.core.settings import VirtualConnectorSettings
from api.v2 import outbound
from api.v2.clock import now
from api.v2.credentials.vc_jwt import sign_jwt
from api.v2.identities import issuer_service

DCP_CONTEXT = "https://w3id.org/dspace-dcp/v1.0/dcp.jsonld"
DCP_NAMESPACE = "https://w3id.org/dspace-dcp/v1.0/"
# The DCP profile of Data Model 2.0 credentials secured as JWTs with a Bitstring Status List.
DCP_PROFILE = "vc20-bssl/jwt"
FORMAT = "VC2_0_JOSE"
TOKEN_SECONDS = 300


class DeliveryError(Exception):
    pass


@dataclass(frozen=True)
class Parcel:
    """What a wallet is to receive, detached from the database."""

    credential_id: str
    type: str
    jwt: str
    claims: dict
    issuer_did: str
    valid_from: str
    valid_until: str
    holder_did: str
    hosted: bool
    credential_service: Optional[str]
    # Set once the wallet has requested the credential.
    holder_pid: Optional[str]


class Wallets(Protocol):
    async def deliver(self, parcel: Parcel) -> bool:
        """True once the wallet holds the credential, False while it still has to request it."""


async def self_issued_token(audience: str) -> str:
    """The issuer service's own DCP token for one request to `audience`."""
    issuer = issuer_service()
    issued = int(now().timestamp())
    payload = {
        "iss": issuer.did,
        "sub": issuer.did,
        "aud": audience,
        "jti": str(uuid4()),
        "iat": issued,
        "nbf": issued,
        "exp": issued + TOKEN_SECONDS,
    }
    token, _ = await asyncio.to_thread(sign_jwt, payload, issuer.signer, typ="JWT")
    return token


def offer_message(parcel: Parcel) -> dict:
    return {
        "@context": [DCP_CONTEXT],
        "type": "CredentialOfferMessage",
        "issuer": issuer_service().did,
        "credentials": [credential_object(parcel.type, parcel.credential_id)],
    }


def credential_object(credential_type: str, object_id: str) -> dict:
    return {
        "id": object_id,
        "type": "CredentialObject",
        "credentialType": credential_type,
        "bindingMethods": ["did:web"],
        "profile": DCP_PROFILE,
        "offerReason": "issuance",
    }


def credential_message(parcel: Parcel) -> dict:
    return {
        "@context": [DCP_CONTEXT],
        "type": "CredentialMessage",
        "issuerPid": parcel.credential_id,
        "holderPid": parcel.holder_pid,
        "status": "ISSUED",
        "credentials": [{"credentialType": parcel.type, "format": FORMAT, "payload": parcel.jwt}],
    }


def _plain(value: object) -> object:
    """A JSON-LD value without its wrapping."""
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict) and "@value" in value[0]:
        return value[0]["@value"]
    if isinstance(value, dict):
        return value.get("@value", value.get("@id", value))
    return value


def read_request(message: dict) -> tuple[Optional[str], list[str]]:
    """The holderPid and the credentials' identifiers of a CredentialRequestMessage. Identity Hub 0.17
    sends it as expanded JSON-LD, where the specification shows the compact form."""

    def term(name: str) -> object:
        return _plain(message.get(name, message.get(f"{DCP_NAMESPACE}{name}")))

    holder_pid, requested = term("holderPid"), term("credentials")
    objects = requested if isinstance(requested, list) else [requested]
    return holder_pid if isinstance(holder_pid, str) else None, [str(o["id"]) for o in objects if isinstance(o, dict) and o.get("id")]


def _manifest(parcel: Parcel, context_id: str) -> dict:
    """The Identity API's form: the signed credential with the fields it searches by."""
    subject = {k: v for k, v in parcel.claims.items() if k != "id"}
    return {
        "id": parcel.credential_id,
        "participantContextId": context_id,
        "verifiableCredentialContainer": {
            "rawVc": parcel.jwt,
            "format": FORMAT,
            "credential": {
                "id": f"urn:uuid:{parcel.credential_id}",
                "type": ["VerifiableCredential", parcel.type],
                "issuer": {"id": parcel.issuer_did},
                "issuanceDate": parcel.valid_from,
                "expirationDate": parcel.valid_until,
                "credentialSubject": [{"id": parcel.holder_did, **subject}],
                "dataModelVersion": "V_2_0",
            },
        },
    }


class IdentityHubWallets:
    async def deliver(self, parcel: Parcel) -> bool:
        if parcel.hosted:
            await self._store_hosted(parcel)
            return True
        if not parcel.credential_service:
            raise DeliveryError("The holder has no credential service.")
        path, message = ("credentials", credential_message(parcel)) if parcel.holder_pid else ("offers", offer_message(parcel))
        url = f"{parcel.credential_service.rstrip('/')}/{path}"
        headers = {"Authorization": f"Bearer {await self_issued_token(parcel.holder_did)}"}
        try:
            response = await outbound.request("POST", url, headers=headers, body=message)
        except outbound.OutboundError as e:
            raise DeliveryError(str(e)) from e
        stored_before = bool(parcel.holder_pid) and response.status_code == 409
        if not response.is_success and not stored_before:
            raise DeliveryError(f"{url} answered {response.status_code}: {response.text[:300]}")
        return bool(parcel.holder_pid)

    async def _store_hosted(self, parcel: Parcel) -> None:
        settings = VirtualConnectorSettings
        context_id = derive_participant_context_id(parcel.holder_did)
        url = f"{settings.identity_hub_identity_url.rstrip('/')}/v1alpha/participants/{context_id}/credentials"
        try:
            async with httpx.AsyncClient(timeout=outbound.TIMEOUT_SECONDS) as client:
                response = await client.post(url, headers={"x-api-key": settings.identity_hub_api_key}, json=_manifest(parcel, context_id))
        except httpx.HTTPError as e:
            raise DeliveryError(f"No answer from {url}.") from e
        # 409: an earlier attempt stored it.
        if not response.is_success and response.status_code != 409:
            raise DeliveryError(f"{url} answered {response.status_code}: {response.text[:300]}")


wallets: Wallets = IdentityHubWallets()


def get_wallets() -> Wallets:
    return wallets
