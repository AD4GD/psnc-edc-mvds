"""The Federated Catalog's credentials for the portal's admin, in the shape of a connector's credentials screen."""
import json
from types import SimpleNamespace

from api.core.dataspace_credentials import ISHARE_MEMBERSHIP_CREDENTIAL, DataspaceCredential
from api.core.settings import FederatedCatalogSettings as FCS
from api.core.settings import VerifiableCredentialsSettings as VCS_SETTINGS
from api.models.dto.requests import DataProcessorClaimsRequest, DeleteCredentialRequest, OrderCredentialsRequest, OrderStatusRequest
from api.services.app.connector_credentials_service import ConnectorCredentialsService
from api.services.app.dataspace_service import dataspace_service
from api.services.app.fc_credential_service import fc_credential_service
from api.services.app.vc_saver_service import vc_saver_service


def _catalog() -> SimpleNamespace:
    return SimpleNamespace(did=FCS.did, participant_context_id=FCS.participant_context_id, is_virtual=False)


def _access() -> dict:
    """Always the catalog's own Identity Hub, whatever address a request carries."""
    return {"identity_hub_identity_url": FCS.identity_hub_identity_url, "identity_hub_api_key": FCS.identity_hub_api_key}


class CatalogCredentialsService(ConnectorCredentialsService):

    async def catalog_state(self) -> dict:
        return await self.state(_catalog(), SimpleNamespace(**_access()))

    async def catalog_order(self, credential_types: list[str]) -> list[dict]:
        await fc_credential_service.ensure_participant_context()
        claims = DataProcessorClaimsRequest(region=FCS.credential_region, purpose=FCS.credential_purpose)
        return await self.order(_catalog(), None, OrderCredentialsRequest(credential_types=credential_types, claims=claims, **_access()))

    async def catalog_order_status(self, requested: OrderStatusRequest) -> list[dict]:
        return await self.order_status(_catalog(), requested.model_copy(update=_access()))

    async def catalog_delete(self, requested: DeleteCredentialRequest) -> dict:
        return await self.delete(_catalog(), requested.model_copy(update=_access()))

    async def _managed(self) -> dict[str, DataspaceCredential]:
        """The hub's types configured for the catalog; on iSHARE also the credential that carries its catalog role."""
        described = {c.type: c for c in (await dataspace_service.description()).credentials}
        own = {t: DataspaceCredential(type=t, issuer=VCS_SETTINGS.vc_issuer_did) for t in fc_credential_service.credential_types()}
        role = described.get(ISHARE_MEMBERSHIP_CREDENTIAL)
        return {**({role.type: role} if role else {}), **own}

    async def _issue_from_hub(self, credential_type, connector, participant, declared, url, key) -> None:
        # not recorded in issued_credentials, which needs a participant
        vc = await fc_credential_service.generate([credential_type])
        await vc_saver_service.push_to_identity_hub(json.dumps(vc[0][0]), connector.participant_context_id, url, key)


catalog_credentials_service = CatalogCredentialsService()
