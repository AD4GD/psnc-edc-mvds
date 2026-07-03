from api.core.logging_config import setup_logging
from api.core.settings import FederatedCatalogSettings
import httpx
from fastapi import FastAPI, HTTPException

logger = setup_logging()

class FederatedCatalogService:

    def __init__(self):
        self.client = None

    async def create_target_node(self, did, dsp_url, participant_context_id):
        """Add a participant as a target node in the Federated Catalog."""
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

    def health(self) -> bool:
        return True

# Singleton instance
federated_catalog_service = FederatedCatalogService()
