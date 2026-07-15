import hashlib
import json
from uuid import uuid4

import httpx
from api.core.logging_config import setup_logging
from api.models.dto.requests import GenerateVcRequest
from api.services.app.vc_generator_service import vc_generator_service
from api.services.clients import async_postgres_service
from fastapi import HTTPException

logger = setup_logging()


class VcSaverService:

    async def generate_and_store(self, connector, participant_id: str | None = None):
      """
      Generate the VC set for a registered connector (its DID + participant
      context ID) and record it in issued_credentials (if participant_id is
      given). No Identity Hub push, no FC registration — those are separate,
      explicit steps.

      Returns the list of created issued_credentials records as dicts (or the
      raw VC manifests when nothing is persisted).
      """
      logger.info(f"Issuing VCs for {connector.did}")

      vcs = await vc_generator_service.create_vc_set(GenerateVcRequest(
        connector_did=connector.did,
        participant_context_id=connector.participant_context_id,
        vc_format="VC1_0_JWT",
        credential_type="MembershipCredential",
      ))

      if not participant_id:
        return [vc for vc, _ in vcs]

      records = []
      for vc_token, credential_type in vcs:
        vc_str = json.dumps(vc_token) if not isinstance(vc_token, str) else vc_token
        vc_hash = hashlib.sha256(vc_str.encode()).hexdigest()
        record = await async_postgres_service.create_issued_credential({
          "id": uuid4(),
          "participant_id": participant_id,
          "credential_type": credential_type,
          "credential_id": uuid4(),
          "credential_hash": vc_hash,
          "credential_storage_ref": None,
          "credential_metadata": {
            "connector_id": str(connector.id),
            "connector_name": connector.name,
            "connector_did": connector.did,
            "participant_context_id": connector.participant_context_id,
            "raw_vc": vc_str,
          },
        })
        records.append(record.to_dict())
      return records

    async def push_to_identity_hub(self, raw_vc: str, participant_context_id: str, identity_hub_identity_url: str, identity_hub_api_key: str):
      """Push a single stored VC manifest to the participant's Identity Hub.
      The API key is used for this request only and never persisted."""
      url = f"{identity_hub_identity_url.rstrip('/')}/v1alpha/participants/{participant_context_id}/credentials"
      headers = {"x-api-key": identity_hub_api_key, "Content-Type": "application/json"}

      try:
        body = json.loads(raw_vc)
      except (TypeError, ValueError):
        body = raw_vc

      async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post(url, headers=headers, json=body)
        if r.status_code not in (204, 409):
          raise HTTPException(status_code=502, detail={"store_credential_error": r.text})

    async def issue_and_store_vcs(self, ctx, participant_id: str | None = None):
      """Bootstrap flow (kept for the API-key protected /issue endpoint and
      init-dataspace): generate VCs and, if an IH API key is provided in ctx,
      push them to the Identity Hub immediately."""
      vcs = await vc_generator_service.create_vc_set(GenerateVcRequest(
        connector_did=ctx.connector_did,
        participant_context_id=ctx.participant_context_id,
        vc_format="VC1_0_JWT",
        credential_type="MembershipCredential",
      ))

      if ctx.identity_hub_api_key:
        for vc, _credential_type in vcs:
          vc_str = json.dumps(vc) if not isinstance(vc, str) else vc
          await self.push_to_identity_hub(
            vc_str, ctx.participant_context_id, ctx.identity_hub_identity_url, ctx.identity_hub_api_key)
      else:
        logger.info("No IH API key provided — generating VCs without pushing to Identity Hub")

      if participant_id:
        for vc_token, credential_type in vcs:
          vc_str = json.dumps(vc_token) if not isinstance(vc_token, str) else vc_token
          vc_hash = hashlib.sha256(vc_str.encode()).hexdigest()
          try:
            await async_postgres_service.create_issued_credential({
              "id": uuid4(),
              "participant_id": participant_id,
              "credential_type": credential_type,
              "credential_id": uuid4(),
              "credential_hash": vc_hash,
              "credential_storage_ref": ctx.identity_hub_identity_url if ctx.identity_hub_api_key else None,
              "credential_metadata": {
                "connector_did": ctx.connector_did,
                "participant_context_id": ctx.participant_context_id,
                "raw_vc": vc_str,
              },
            })
          except Exception as e:
            logger.error(f"Failed to save issued credential to DB: {e}", exc_info=True)

      return [vc for vc, _ in vcs]


vc_saver_service = VcSaverService()
