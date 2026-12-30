"""Set-up of hosted participants (core 9.5): a tenant of the data space's hosted connector, with its
own DID, key pair, wallet and dashboard account."""
import asyncio
from dataclasses import dataclass
from typing import Protocol

from api.core.logging_config import setup_logging
from api.core.settings import VirtualConnectorSettings
from api.services.clients import async_postgres_service, keycloak_service, virtual_connector_service
from api.v2.ids import slug
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

logger = setup_logging()


class HostingUnavailable(Exception):
    pass


@dataclass(frozen=True)
class HostedConnector:
    did: str
    dsp_endpoint: str
    credential_service: str
    username: str
    temporary_password: str
    dashboard_url: str


class Hosting(Protocol):
    def did_of(self, name: str, number: int) -> str:
        """The DID that `provision` will create."""

    async def provision(self, name: str, number: int) -> HostedConnector:
        """Creates the connector of application `number`, replacing what a failed attempt left behind."""

    async def remove(self, connector: HostedConnector) -> None: ...


def context_id(name: str, number: int) -> str:
    """The tenant's id and the last segment of its DID. The application number makes it unique."""
    return f"{slug(name) or 'participant'}-{number}"


def new_key_pair() -> tuple[str, str]:
    """A P-256 pair as PEM (public, private), the algorithm the hosted connector signs with (9.4)."""
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return public.decode(), private.decode()


class VirtualConnectorHosting:
    def did_of(self, name: str, number: int) -> str:
        return f"{VirtualConnectorSettings.did_prefix}{context_id(name, number)}"

    async def provision(self, name: str, number: int) -> HostedConnector:
        tenant, did = context_id(name, number), self.did_of(name, number)
        try:
            # The connector answers a create for an existing tenant with success, so a tenant that
            # registered through API v1 under this name would be taken over without this check.
            if await async_postgres_service.get_connector_by_did(did):
                raise HostingUnavailable(f"The tenant {tenant} belongs to a connector registered through API v1.")
            token = await virtual_connector_service.get_management_token()
            await self._remove(token, tenant, did)
            return await self._create(token, tenant, did)
        except HostingUnavailable:
            raise
        except Exception as e:
            raise HostingUnavailable(f"{type(e).__name__}: {getattr(e, 'detail', None) or e}") from e

    async def _create(self, token: str, tenant: str, did: str) -> HostedConnector:
        settings = VirtualConnectorSettings
        secret_alias = f"{tenant}-sts-secret"
        public_key, private_key = new_key_pair()
        try:
            await virtual_connector_service.create_participant_context(token, tenant, did)
            await virtual_connector_service.provision_keys(did, public_key, private_key)
            await virtual_connector_service.set_config(token, tenant, did, secret_alias)
            await virtual_connector_service.create_ih_participant_context(tenant, did, secret_alias, public_key)
            _, password = await asyncio.to_thread(keycloak_service.create_connector_user, tenant, tenant, realm=settings.kc_realm)
        except Exception:
            await self._remove(token, tenant, did)
            raise
        return HostedConnector(
            did=did,
            dsp_endpoint=f"{settings.dsp_url.rstrip('/')}/{tenant}",
            credential_service=f"{settings.identity_hub_credentials_url.rstrip('/')}/v1/participants/{tenant}",
            username=tenant,
            temporary_password=password,
            dashboard_url=settings.dashboard_url,
        )

    async def _remove(self, token: str, tenant: str, did: str) -> None:
        realm = VirtualConnectorSettings.kc_realm
        user = await asyncio.to_thread(keycloak_service.get_user_by_username, tenant, realm=realm)
        if user:
            await asyncio.to_thread(keycloak_service.delete_user, user["id"], realm=realm)
        await virtual_connector_service.delete_ih_participant_context(tenant)
        await virtual_connector_service.delete_keys(did)
        await virtual_connector_service.delete_participant_context(token, tenant)

    async def remove(self, connector: HostedConnector) -> None:
        try:
            await self._remove(await virtual_connector_service.get_management_token(), connector.username, connector.did)
        except Exception as e:
            logger.error(f"The hosted connector {connector.username} was not removed: {e}")


hosting: Hosting = VirtualConnectorHosting()


def get_hosting() -> Hosting:
    return hosting
