from api.core.logging_config import setup_logging
from api.core.settings import FederatedCatalogSettings, OnboardingSettings
import httpx
from fastapi import FastAPI, HTTPException

logger = setup_logging()

def pushes_targets() -> bool:
    configured = FederatedCatalogSettings.push_targets
    return configured if configured is not None else not OnboardingSettings.ishare


class FederatedCatalogService:

    def __init__(self):
        self.client = None

    async def create_target_node(self, did, dsp_url, participant_context_id):
        """Add a connector as a target node in the Federated Catalog."""
        return await self.put_target_node(did, f"{dsp_url.rstrip('/')}/{participant_context_id}/2025-1")

    async def put_target_node(self, did, dsp_address):
        """Add or replace the target node of a DID; dsp_address includes the protocol version.

        The FC keys target nodes by the DID (node id doubles as the DSP
        counterPartyId), so there is exactly one entry per DID.
        """
        if not pushes_targets():
            logger.info(f"Not pushing '{did}' to the Federated Catalog: it discovers targets itself")
            return {}
        url = f"{FederatedCatalogSettings.targets_url}/v1/targets"
        headers = {"x-api-key": FederatedCatalogSettings.api_key, "Content-Type": "application/json"}
        body = {
            "participantId": did,
            "url": dsp_address,
            "supportedProtocols": ["dataspace-protocol-http:2025-1"]
        }

        async with httpx.AsyncClient(timeout=10) as client:
          r = await client.post(url, headers=headers, json=body)
          if r.status_code not in (200, 201, 204):
              raise HTTPException(status_code=502, detail={"create_target_node_error": r.text})
          return r.json() if r.text else {}

    async def delete_target_node(self, did) -> bool:
        """Remove a target node from the Federated Catalog (keyed by DID).

        Posts the DID in the body rather than the path: a did:web with a port carries a
        literal %3A, which the FC's servlet container would percent-decode out of a path
        param. Returns False when the node was already gone (404).
        """
        if not pushes_targets():
            return False
        url = f"{FederatedCatalogSettings.targets_url}/v1/targets/delete"
        headers = {"x-api-key": FederatedCatalogSettings.api_key, "Content-Type": "application/json"}

        async with httpx.AsyncClient(timeout=10) as client:
          r = await client.post(url, headers=headers, json={"participantId": did})
          if r.status_code not in (200, 204, 404):
              raise HTTPException(status_code=502, detail={"delete_target_node_error": r.text})
          return r.status_code != 404

    async def list_target_nodes(self) -> list:
        """All target nodes the crawler visits: `[{id, name, url, supportedProtocols}]`."""
        url = f"{FederatedCatalogSettings.targets_url}/v1/targets"
        headers = {"x-api-key": FederatedCatalogSettings.api_key, "Content-Type": "application/json"}

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(url, headers=headers)
        except httpx.RequestError as exc:
            raise HTTPException(status_code=502, detail=f"Could not reach Federated Catalog: {exc}")

        if r.status_code == 204 or not r.text:
            return []
        if r.status_code not in (200, 201):
            raise HTTPException(status_code=502, detail=f"FC returned {r.status_code}: {r.text}")
        return r.json()

    async def get_dataspace(self) -> dict:
        """Whom the catalog trusts: `{configuration, runtime, source}`, runtime null while nothing was applied."""
        return await self._dataspace("GET")

    async def set_dataspace(self, description: dict) -> dict:
        return await self._dataspace("PUT", description)

    async def _dataspace(self, method: str, body: dict | None = None) -> dict:
        url = f"{FederatedCatalogSettings.management_url.rstrip('/')}/v5beta/dataspace"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.request(method, url, headers={"x-api-key": FederatedCatalogSettings.api_key}, json=body)
        except httpx.RequestError as exc:
            raise HTTPException(status_code=502, detail=f"Could not reach Federated Catalog: {exc}")
        if r.status_code != 200:
            raise HTTPException(status_code=502, detail=f"FC returned {r.status_code}: {r.text}")
        return r.json()

    def health(self) -> bool:
        return True

# Singleton instance
federated_catalog_service = FederatedCatalogService()
