from api.core.logging_config import setup_logging
from api.core.settings import FederatedCatalogSettings, OnboardingSettings
import httpx
from fastapi import FastAPI, HTTPException

logger = setup_logging()

def _pushes_targets() -> bool:
    configured = FederatedCatalogSettings.push_targets
    return configured if configured is not None else not OnboardingSettings.ishare


async def _call_catalog(method: str, url: str, body: dict | None = None, accepted: tuple = (200, 201, 204)) -> httpx.Response:
    """What the catalog answered goes to the log; the caller, who may be a portal user, gets a sentence."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.request(method, url, headers={"x-api-key": FederatedCatalogSettings.api_key}, json=body)
    except httpx.RequestError as exc:
        logger.error(f"Federated Catalog unreachable: {method} {url}: {exc!r}")
        raise HTTPException(status_code=502, detail="The Federated Catalog does not respond. Try again in a few minutes.")
    if r.status_code in accepted:
        return r
    if r.status_code in (401, 403):
        logger.error(f"Federated Catalog refused FEDERATED_CATALOG_API_KEY: {method} {url}: {r.status_code} {r.text}")
        raise HTTPException(status_code=502, detail="The Federated Catalog does not accept this hub's access key. "
                                                    "Ask the operator of the hub to set the catalog's current key.")
    logger.error(f"Federated Catalog failed: {method} {url}: {r.status_code} {r.text}")
    raise HTTPException(status_code=502, detail="The Federated Catalog could not complete the request. The reason is in the hub's log.")


class FederatedCatalogService:

    def __init__(self):
        self.client = None

    async def create_target_node(self, did, dsp_url, participant_context_id):
        """Add a connector as a target node in the Federated Catalog.

        The FC keys target nodes by the DID (node id doubles as the DSP
        counterPartyId), so there is exactly one entry per DID.
        """
        if not _pushes_targets():
            logger.info(f"Not pushing '{did}' to the Federated Catalog: it discovers targets itself")
            return {}
        url = f"{FederatedCatalogSettings.targets_url}/v1/targets"
        body = {
            "participantId": did,
            "url": f"{dsp_url.rstrip('/')}/{participant_context_id}/2025-1",
            "supportedProtocols": ["dataspace-protocol-http:2025-1"]
        }

        r = await _call_catalog("POST", url, body)
        return r.json() if r.text else {}

    async def delete_target_node(self, did) -> bool:
        """Remove a target node from the Federated Catalog (keyed by DID).

        Posts the DID in the body rather than the path: a did:web with a port carries a
        literal %3A, which the FC's servlet container would percent-decode out of a path
        param. Returns False when the node was already gone (404).
        """
        if not _pushes_targets():
            return False
        url = f"{FederatedCatalogSettings.targets_url}/v1/targets/delete"
        r = await _call_catalog("POST", url, {"participantId": did}, accepted=(200, 204, 404))
        return r.status_code != 404

    async def list_target_nodes(self) -> list:
        """All target nodes the crawler visits: `[{id, name, url, supportedProtocols}]`."""
        url = f"{FederatedCatalogSettings.targets_url}/v1/targets"
        r = await _call_catalog("GET", url)
        return r.json() if r.text else []

    async def get_dataspace(self) -> dict:
        """Whom the catalog trusts: `{configuration, runtime, source}`, runtime null while nothing was applied."""
        return await self._dataspace("GET")

    async def set_dataspace(self, description: dict) -> dict:
        return await self._dataspace("PUT", description)

    async def _dataspace(self, method: str, body: dict | None = None) -> dict:
        url = f"{FederatedCatalogSettings.management_url.rstrip('/')}/v5beta/dataspace"
        return (await _call_catalog(method, url, body, accepted=(200,))).json()

    def health(self) -> bool:
        return True

# Singleton instance
federated_catalog_service = FederatedCatalogService()
