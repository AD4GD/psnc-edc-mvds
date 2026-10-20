"""Provisions the Federated Catalog's participant context in its Identity Hub.

The catalog holds credentials like any participant, which requires a participant
context to hold them. Participants get theirs through the portal; the catalog has no
portal user, so its context existed only because someone ran
deployment/scripts/init-identity-hub by hand. This mirrors that script's phases 2-3 for
the catalog alone, so the hub - the dataspace authority - provisions it itself.

Every step is idempotent, because this runs on every hub start: an existing AES key
and signing key are left alone, bootstrap answers `already_exists`, and a duplicate
participant context comes back as 409.
"""
import base64
import os

import httpx
from api.core.logging_config import setup_logging
from api.core.settings import FederatedCatalogSettings as FCS
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException

logger = setup_logging()

_TIMEOUT = 15
_AES_KEY_BYTES = 32
# The vault name the catalog's Identity Hub signs its tokens with (edc.iam.sts.privatekey.alias).
_SIGNING_KEY_ALIAS = "key-1"


def _fail(key: str, message: str) -> HTTPException:
    """502 like the sibling clients: a failure here is an upstream one, and the retry
    loop in fc_credential_service treats it as transient."""
    return HTTPException(status_code=502, detail={key: message})


class FederatedCatalogIdentityHubService:
    async def ensure_participant_context(self) -> None:
        """Bring the catalog's Identity Hub to the point where VCs can be pushed."""
        await self._ensure_aes_key()
        api_key = await self._bootstrap_super_user()
        public_key_pem = await self._ensure_signing_key()
        await self._create_participant_context(api_key, public_key_pem)

    async def _ensure_aes_key(self) -> None:
        """Seed the Identity Hub's encryption key, but only when the vault has none:
        the hub encrypts participant secrets with it, so replacing a live key would
        make everything already encrypted under it unreadable."""
        if not (FCS.vault_url and FCS.vault_token):
            logger.info("Federated Catalog vault not configured - skipping AES key seeding")
            return

        url = f"{FCS.vault_url.rstrip('/')}/v1/{FCS.vault_secret_mount}/data/{FCS.aes_key_alias}"
        headers = {"X-Vault-Token": FCS.vault_token, "Content-Type": "application/json"}

        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            existing = await client.get(url, headers=headers)
            if existing.status_code == 200:
                logger.info(f"Federated Catalog AES key '{FCS.aes_key_alias}' already present")
                return
            if existing.status_code != 404:
                raise _fail("fc_aes_key_error",
                            f"Vault responded {existing.status_code} reading '{FCS.aes_key_alias}': {existing.text}")

            aes_key = base64.b64encode(os.urandom(_AES_KEY_BYTES)).decode()
            created = await client.post(url, headers=headers, json={"data": {"content": aes_key}})
            if created.status_code not in (200, 204):
                raise _fail("fc_aes_key_error",
                            f"Vault responded {created.status_code} seeding '{FCS.aes_key_alias}': {created.text}")
            logger.info(f"Seeded Federated Catalog AES key '{FCS.aes_key_alias}'")

    async def _ensure_signing_key(self) -> str:
        """Mirrors init-identity-hub's signing key: reuse the private key already in the
        vault, else generate a P-256 pair into it. Returns the public key to publish."""
        if not (FCS.vault_url and FCS.vault_token):
            logger.info("Federated Catalog vault not configured - publishing the configured public key")
            return FCS.normalized_sts_public_key_pem

        url = f"{FCS.vault_url.rstrip('/')}/v1/{FCS.vault_secret_mount}/data/{_SIGNING_KEY_ALIAS}"
        headers = {"X-Vault-Token": FCS.vault_token, "Content-Type": "application/json"}

        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            existing = await client.get(url, headers=headers)
            if existing.status_code == 200:
                private_pem = existing.json()["data"]["data"]["content"]
                private_key = serialization.load_pem_private_key(private_pem.encode(), password=None)
                logger.info(f"Federated Catalog signing key '{_SIGNING_KEY_ALIAS}' already present")
            elif existing.status_code == 404:
                private_key = ec.generate_private_key(ec.SECP256R1())
                private_pem = private_key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.TraditionalOpenSSL,
                    serialization.NoEncryption(),
                ).decode()
                created = await client.post(url, headers=headers, json={"data": {"content": private_pem}})
                if created.status_code not in (200, 204):
                    raise _fail("fc_signing_key_error",
                                f"Vault responded {created.status_code} storing '{_SIGNING_KEY_ALIAS}': {created.text}")
                logger.info(f"Generated Federated Catalog signing key '{_SIGNING_KEY_ALIAS}'")
            else:
                raise _fail("fc_signing_key_error",
                            f"Vault responded {existing.status_code} reading '{_SIGNING_KEY_ALIAS}': {existing.text}")

        return private_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode()

    async def _bootstrap_super_user(self) -> str:
        """Create the Identity Hub super-user and return the API key to create the
        participant context with. A freshly created hub reports its key here; that key
        wins over the configured one, which may be a stale copy."""
        if not FCS.identity_hub_base_url:
            logger.info("Federated Catalog identity hub base URL not configured - skipping bootstrap")
            return FCS.identity_hub_api_key

        url = f"{FCS.identity_hub_base_url.rstrip('/')}/api/bootstrap"
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.post(url, headers={"Content-Type": "application/json"})

        if r.status_code == 503:
            raise _fail("fc_bootstrap_error", f"Identity Hub vault is not ready: {r.text}")
        if r.status_code != 200:
            raise _fail("fc_bootstrap_error", f"Identity Hub bootstrap responded {r.status_code}: {r.text}")

        body = r.json() if r.text else {}
        if body.get("status") == "created":
            logger.info(f"Created Federated Catalog Identity Hub super-user '{body.get('participantId')}'")
            return body.get("apiKey") or FCS.identity_hub_api_key

        logger.info("Federated Catalog Identity Hub super-user already exists")
        return FCS.identity_hub_api_key

    async def _create_participant_context(self, api_key: str, public_key_pem: str) -> None:
        """Mirrors init-identity-hub phase 3. `keyId` is a DID URL (verifiers reject a
        `kid` that is not one); `privateKeyAlias` is the vault name of the signing key
        the Identity Hub is configured to use."""
        pcid = FCS.participant_context_id
        url = f"{FCS.identity_hub_identity_url.rstrip('/')}/v1alpha/participants"
        body = {
            "roles": [],
            "serviceEndpoints": [
                {
                    "type": "CredentialService",
                    "serviceEndpoint": f"{FCS.identity_hub_credentials_url.rstrip('/')}/v1/participants/{pcid}",
                    "id": "credentialservice-1",
                },
                {
                    "type": "ProtocolEndpoint",
                    "serviceEndpoint": f"{FCS.dsp_url.rstrip('/')}/{pcid}",
                    "id": "dsp",
                },
            ],
            "active": True,
            "participantContextId": pcid,
            "did": FCS.did,
            "keys": [
                {
                    "keyId": f"{FCS.did}#key-1",
                    "privateKeyAlias": _SIGNING_KEY_ALIAS,
                    "publicKeyPem": public_key_pem,
                }
            ],
            "additionalProperties": {"clientSecret": FCS.sts_client_secret_alias},
        }
        headers = {"x-api-key": api_key, "Content-Type": "application/json"}

        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.post(url, headers=headers, json=body)

        if r.status_code == 409:
            logger.info(f"Federated Catalog participant context '{pcid}' already exists")
            return
        if r.status_code not in (200, 201, 204):
            raise _fail("fc_create_participant_error",
                        f"Identity Hub responded {r.status_code} creating '{pcid}': {r.text}")
        logger.info(f"Created Federated Catalog participant context '{pcid}' ({FCS.did})")


fc_identity_hub_service = FederatedCatalogIdentityHubService()
