from api.core.logging_config import setup_logging
from api.core.settings import FederatedCatalogSettings
import httpx
from fastapi import FastAPI, HTTPException

logger = setup_logging()

class FederatedCatalogService:

    def __init__(self):
        self.client = None

    async def create_target_node(self, did, dsp_url, participant_context_id):
        """Add a connector as a target node in the Federated Catalog.

        The FC keys target nodes by the DID (node id doubles as the DSP
        counterPartyId), so there is exactly one entry per DID.
        """
        url = f"{FederatedCatalogSettings.targets_url}/v1/targets"
        headers = {"x-api-key": FederatedCatalogSettings.api_key, "Content-Type": "application/json"}
        body = {
            "participantId": did,
            "url": f"{dsp_url.rstrip('/')}/{participant_context_id}/2025-1",
            "supportedProtocols": ["dataspace-protocol-http:2025-1"]
        }

        async with httpx.AsyncClient(timeout=10) as client:
          r = await client.post(url, headers=headers, json=body)
          if r.status_code not in (200, 201, 204):
              raise HTTPException(status_code=502, detail={"create_target_node_error": r.text})
          return r.json() if r.text else {}

    async def delete_target_node(self, did):
        """Remove a target node from the Federated Catalog (keyed by DID).

        Posts the DID in the body rather than the path: a did:web with a port carries a
        literal %3A, which the FC's servlet container would percent-decode out of a path
        param. 404 means the node was already gone.
        """
        url = f"{FederatedCatalogSettings.targets_url}/v1/targets/delete"
        headers = {"x-api-key": FederatedCatalogSettings.api_key, "Content-Type": "application/json"}

        async with httpx.AsyncClient(timeout=10) as client:
          r = await client.post(url, headers=headers, json={"participantId": did})
          if r.status_code not in (200, 204, 404):
              raise HTTPException(status_code=502, detail={"delete_target_node_error": r.text})

    def health(self) -> bool:
        return True

# Singleton instance
federated_catalog_service = FederatedCatalogService()
