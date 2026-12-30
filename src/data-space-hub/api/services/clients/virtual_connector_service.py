"""Client for the dataspace-provided virtual connector.

Talks to the EDC connector management API (v5beta) and the virtual connector's
Identity Hub to provision a new participant context on the participant's behalf
(they can't hold the connector/IH admin credentials themselves).
"""
from urllib.parse import quote

import httpx
from api.core.identifiers import derive_participant_context_id
from api.core.logging_config import setup_logging
from api.core.settings import VirtualConnectorSettings as VCS
from fastapi import HTTPException

logger = setup_logging()

MGMT_CONTEXT = ["https://w3id.org/edc/connector/management/v2"]
_TIMEOUT = 15
# Keycloak rejects anything shorter with error-invalid-length
MIN_LOGIN_LENGTH = 3
MAX_LOGIN_LENGTH = 64


def key_id(did: str) -> str:
    """Published verification-method id / token `kid`. Must stay the full DID -
    verifiers reject a `kid` that is not a DID URL. Never a vault name."""
    return f"{did}#key-1"


def public_key_alias(did: str) -> str:
    """Vault name of the public key. Keyed by participant context id, not the DID:
    the vault refuses the long name. Unique per participant, so safe."""
    return f"{derive_participant_context_id(did)}#key-1"


def private_key_alias(did: str) -> str:
    """Vault name of the private key - see `public_key_alias`."""
    return f"{derive_participant_context_id(did)}#key-1-private"


def ishare_key_alias(ctx_id: str) -> str:
    """Vault name of the tenant's iSHARE private key, written by `provision_ishare_material`."""
    return f"ishare-key-{ctx_id}"


def ishare_cert_alias(ctx_id: str) -> str:
    """Vault name of the tenant's iSHARE certificate chain - see `ishare_key_alias`."""
    return f"ishare-cert-{ctx_id}"


class VirtualConnectorService:
    # ── Auth ──────────────────────────────────────────────────────────
    async def get_management_token(self, username: str = VCS.kc_username, password: str = VCS.kc_password) -> str:
        """Obtain a Keycloak bearer for the management API (Resource-Owner Password
        grant), by default as the service account that provisions tenants."""
        data = {
            "grant_type": "password",
            "client_id": VCS.kc_client_id,
            "username": username,
            "password": password,
        }
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            try:
                r = await client.post(
                    VCS.kc_token_url, data=data,
                    headers={"content-type": "application/x-www-form-urlencoded"},
                )
            except httpx.RequestError as exc:
                raise HTTPException(status_code=502, detail={"virtual_connector_token_error": f"Could not reach Keycloak at {VCS.kc_token_url}: {exc}"})
        if r.status_code != 200:
            raise HTTPException(status_code=502, detail={"virtual_connector_token_error": f"Keycloak responded {r.status_code}: {r.text}"})
        return r.json()["access_token"]

    # ── Connector management API (v5beta) ─────────────────────────────
    async def create_participant_context(self, token: str, login: str, did: str) -> str:
        """Create the participant context in the connector, forcing the login as
        its `@id` (the connector otherwise auto-generates a GUID). Returns the id
        to use for follow-up calls (the response `@id`, i.e. the login).

        NOTE: the connector's create ignores a top-level `participantContextId`
        (auto-generating a GUID `@id`) and 500s if you send both - the `@id`
        field is the one that sets the participant context id."""
        url = f"{VCS.management_url.rstrip('/')}/v5beta/participants"
        body = {
            "@context": MGMT_CONTEXT,
            "@type": "ParticipantContext",
            "@id": login,
            "identity": did,
            "properties": {"name": did},
        }
        data = await self._send(token, "POST", url, body, "create_participant_context")
        if isinstance(data, dict) and data.get("@id"):
            return str(data["@id"])
        return login

    async def set_config(self, token: str, ctx_id: str, did: str, sts_secret_alias: str,
                         ishare_client_id: str | None = None) -> None:
        url = f"{VCS.management_url.rstrip('/')}/v5beta/participants/{ctx_id}/config"
        entries = {
            "edc.dataspace.profiles": VCS.dataspace_profile,
            "edc.participant.id": did,
            "edc.iam.sts.oauth.token.url": VCS.sts_token_url,
            "edc.iam.sts.oauth.client.id": did,
            "edc.iam.sts.oauth.client.secret.alias": sts_secret_alias,
            "edc.transfer.proxy.token.verifier.publickey.alias": public_key_alias(did),
            "edc.transfer.proxy.token.signer.privatekey.alias": private_key_alias(did),
        }
        if ishare_client_id:
            # Only what belongs to this party: its iSHARE id and where its key and certificate
            # live. The registry endpoint and its aud are the dataspace's, so they stay in the
            # connector's own configuration, and the DID is already in edc.participant.id above.
            # Without a key and certificate under these aliases the connector ignores the block:
            # the PR checks client_id against the certificate serialNumber.
            #
            # These are public entries on purpose. They hold vault NAMES, not secrets - the same
            # names the single-tenant connectors carry in plain ConfigMaps - and the connector
            # encrypts privateEntries with AES, so a runtime without an AES key alias answers any
            # non-empty privateEntries with 500 "Unsupported encryption algorithm: aes".
            entries["ishare.client.id"] = ishare_client_id
            entries["ishare.vault.key.secret"] = ishare_key_alias(ctx_id)
            entries["ishare.vault.cert.secret"] = ishare_cert_alias(ctx_id)

        body = {
            "@context": MGMT_CONTEXT,
            "@type": "ParticipantContextConfig",
            "entries": entries,
            "privateEntries": {},
        }
        await self._send(token, "PUT", url, body, "set_config")

    async def get_config_entries(self, token: str, ctx_id: str) -> dict:
        """Public entries of the participant context config - the connector's own record of
        what it runs with, and where the iSHARE party id and vault names live."""
        url = f"{VCS.management_url.rstrip('/')}/v5beta/participants/{ctx_id}/config"
        data = await self._send(token, "GET", url, None, "get_config", ok_codes=(200, 404))
        entries = data.get("entries") if isinstance(data, dict) else None
        # The connector serialises entries as a JSON-LD @json literal; depending on how the
        # response is compacted they arrive either bare or wrapped in @value.
        if isinstance(entries, dict) and "@value" in entries:
            entries = entries["@value"]
        return entries if isinstance(entries, dict) else {}

    async def delete_participant_context(self, token: str, ctx_id: str) -> None:
        """Best-effort rollback of a created connector participant context."""
        url = f"{VCS.management_url.rstrip('/')}/v5beta/participants/{ctx_id}"
        try:
            await self._send(token, "DELETE", url, None, "delete_participant_context", ok_codes=(200, 204, 404))
        except Exception as exc:  # pylint: disable=W0718
            logger.warning(f"Rollback: failed to delete connector participant context {ctx_id}: {exc}")

    # ── Identity Hub participant context ──────────────────────────────
    async def create_ih_participant_context(self, login: str, did: str, sts_secret_alias: str, public_key_pem: str | None = None) -> None:
        """Create the participant context in the virtual connector's Identity Hub
        (mirrors deployment/scripts/init-identity-hub). Uses the shared signing key
        and the IH super-user key; the IH provisions the STS client secret under
        the given alias. `keyId` is a DID URL, `privateKeyAlias` a vault name."""
        url = f"{VCS.identity_hub_identity_url.rstrip('/')}/v1alpha/participants"
        body = {
            "roles": [],
            "serviceEndpoints": [
                {
                    "type": "CredentialService",
                    "serviceEndpoint": f"{VCS.identity_hub_credentials_url.rstrip('/')}/v1/participants/{login}",
                    "id": "credentialservice-1",
                },
                {
                    "type": "ProtocolEndpoint",
                    "serviceEndpoint": f"{VCS.dsp_url.rstrip('/')}/{login}",
                    "id": "dsp",
                },
            ],
            "active": True,
            "participantContextId": login,
            "did": did,
            "keys": [
                {
                    "keyId": key_id(did),
                    "privateKeyAlias": private_key_alias(did),
                    "publicKeyPem": public_key_pem or VCS.normalized_public_key_pem,
                }
            ],
            "additionalProperties": {"clientSecret": sts_secret_alias},
        }
        headers = {"x-api-key": VCS.identity_hub_api_key, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            try:
                r = await client.post(url, headers=headers, json=body)
            except httpx.RequestError as exc:
                raise HTTPException(status_code=502, detail={"ih_create_participant_error": f"Could not reach Identity Hub at {url}: {exc}"})
        if r.status_code not in (200, 201, 204, 409):
            raise HTTPException(status_code=502, detail={"ih_create_participant_error": f"Identity Hub responded {r.status_code}: {r.text}"})

    async def delete_ih_participant_context(self, login: str) -> None:
        """Best-effort rollback of a created IH participant context."""
        url = f"{VCS.identity_hub_identity_url.rstrip('/')}/v1alpha/participants/{login}"
        headers = {"x-api-key": VCS.identity_hub_api_key}
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                await client.delete(url, headers=headers)
        except Exception as exc:  # pylint: disable=W0718
            logger.warning(f"Rollback: failed to delete IH participant context {login}: {exc}")

    # ── Virtual dataspace vault: per-participant key pair ─────────────
    def _vault_url(self, alias: str, api: str) -> str:
        # EDC stores keys under quote(alias); vault url-decodes the HTTP path once,
        # so double-encode the segment to land on that exact logical name.
        seg = quote(quote(alias, safe=""), safe="")
        return f"{VCS.vault_url.rstrip('/')}/v1/{VCS.vault_secret_mount}/{api}/{seg}"

    async def provision_keys(self, did: str, public_key_pem: str | None = None, private_key_pem: str | None = None) -> None:
        """Write the participant's public + private keys into the virtual dataspace
        vault under per-participant aliases (KV v2, `{content: <pem>}`)."""
        await self._write_secrets([
            (public_key_alias(did), public_key_pem or VCS.normalized_public_key_pem),
            (private_key_alias(did), private_key_pem or VCS.normalized_private_key_pem),
        ])

    async def delete_keys(self, did: str) -> None:
        """Best-effort removal of the participant's key pair from the vault."""
        await self._delete_secrets(public_key_alias(did), private_key_alias(did))

    async def provision_ishare_material(self, ctx_id: str, private_key_pem: str, certificate_chain_pem: str) -> None:
        """Write the tenant's CA-issued iSHARE key and certificate chain into the vault.

        Writing the key first would leave a party half-provisioned if the chain write
        failed, so a partial write is rolled back."""
        try:
            await self._write_secrets([
                (ishare_key_alias(ctx_id), private_key_pem),
                (ishare_cert_alias(ctx_id), certificate_chain_pem),
            ])
        except HTTPException:
            await self.delete_ishare_material(ctx_id)
            raise

    async def delete_ishare_material(self, ctx_id: str) -> None:
        """Best-effort removal of the tenant's iSHARE key and certificate from the vault."""
        await self._delete_secrets(ishare_key_alias(ctx_id), ishare_cert_alias(ctx_id))

    async def read_ishare_certificate(self, ctx_id: str) -> str | None:
        """The tenant's stored certificate chain, or None when it has no iSHARE identity."""
        headers = {"X-Vault-Token": VCS.vault_token}
        url = self._vault_url(ishare_cert_alias(ctx_id), "data")
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            try:
                r = await client.get(url, headers=headers)
            except httpx.RequestError as exc:
                raise HTTPException(status_code=502, detail={"vault_read_error": f"Could not reach vault at {VCS.vault_url}: {exc}"})
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise HTTPException(status_code=502, detail={"vault_read_error": f"vault responded {r.status_code}: {r.text}"})
        return (r.json().get("data") or {}).get("data", {}).get("content")

    async def _write_secrets(self, entries: list[tuple[str, str]]) -> None:
        headers = {"X-Vault-Token": VCS.vault_token, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            for alias, pem in entries:
                url = self._vault_url(alias, "data")
                try:
                    r = await client.post(url, headers=headers, json={"data": {"content": pem}})
                except httpx.RequestError as exc:
                    raise HTTPException(status_code=502, detail={"vault_write_error": f"Could not reach vault at {VCS.vault_url}: {exc}"})
                if r.status_code not in (200, 204):
                    raise HTTPException(status_code=502, detail={"vault_write_error": f"{alias}: vault responded {r.status_code}: {r.text}"})

    async def _delete_secrets(self, *aliases: str) -> None:
        headers = {"X-Vault-Token": VCS.vault_token}
        for alias in aliases:
            try:
                async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                    await client.delete(self._vault_url(alias, "metadata"), headers=headers)
            except Exception as exc:  # pylint: disable=W0718
                logger.warning(f"Failed to delete vault secret '{alias}': {exc}")

    # ── internal ──────────────────────────────────────────────────────
    async def _send(self, token: str, method: str, url: str, body, op: str, ok_codes=(200, 201, 204, 409)):
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        logger.info(f"virtual-connector {op}: {method} {url}")
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            try:
                r = await client.request(method, url, headers=headers, json=body)
            except httpx.RequestError as exc:
                raise HTTPException(status_code=502, detail={f"{op}_error": f"Could not reach virtual connector at {url}: {exc}"})
        if r.status_code not in ok_codes:
            raise HTTPException(status_code=502, detail={f"{op}_error": f"Virtual connector responded {r.status_code}: {r.text}"})
        try:
            return r.json() if r.text else {}
        except ValueError:
            return {}


virtual_connector_service = VirtualConnectorService()
