import hashlib
import json
from uuid import uuid4

import httpx
from api.core.database import AsyncSessionLocal
from api.core.dataspace_credentials import DEFAULT_PURPOSE, DEFAULT_REGION
from api.core.logging_config import setup_logging
from api.models.dto.requests import GenerateVcRequest
from api.services.app.vc_generator_service import (
    DATAPROCESSOR_CREDENTIAL,
    MEMBERSHIP_CREDENTIAL,
    SUPPORTED_CREDENTIAL_TYPES,
    build_dataprocessor_claims,
    build_membership_claims,
    vc_generator_service,
)
from api.services.clients import async_postgres_service
from api.v2.services import roles
from fastapi import HTTPException

logger = setup_logging()


def vc_id_of(manifest) -> str:
    """The VC's own id, which the revocation status list is keyed on."""
    manifest = json.loads(manifest) if isinstance(manifest, str) else manifest
    return manifest["verifiableCredentialContainer"]["credential"]["id"]


class VcSaverService:

    async def memberships_moved_to_v2(self) -> bool:
      """Once an issuer is appointed, a membership rests on an admission decision (PTF 11.2) and is issued by API v2 only."""
      async with AsyncSessionLocal() as session:
        return await roles.issuer_was_appointed(session)

    async def assert_membership_issuable(self):
      if await self.memberships_moved_to_v2():
        raise HTTPException(status_code=409, detail="The data space admits its participants through the application procedure of API v2, "
                                                    "which issues the MembershipCredential after the admission decision.")

    async def generate_and_store(self, connector, credential_types, claims_by_type, participant_id: str | None = None):
      """
      Generate the requested VC set for a registered connector (its DID +
      participant context ID) and record it in issued_credentials (if
      participant_id is given). No Identity Hub push, no FC registration -
      those are separate, explicit steps.

      Returns the list of created issued_credentials records as dicts (or the
      raw VC manifests when nothing is persisted).
      """
      if MEMBERSHIP_CREDENTIAL in credential_types:
        await self.assert_membership_issuable()
      logger.info(f"Issuing {credential_types} for {connector.did}")

      vcs = await vc_generator_service.create_vc_set(GenerateVcRequest(
        connector_did=connector.did,
        participant_context_id=connector.participant_context_id,
        vc_format="VC1_0_JWT",
        credential_types=credential_types,
        claims_by_type=claims_by_type,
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
          "credential_id": vc_id_of(vc_token),
          "credential_hash": vc_hash,
          "credential_storage_ref": None,
          "credential_metadata": {
            "connector_id": str(connector.id),
            "connector_name": connector.name,
            "connector_did": connector.did,
            "participant_context_id": connector.participant_context_id,
            "claims": claims_by_type.get(credential_type, {}),
            "raw_vc": vc_str,
          },
        })
        records.append(record.to_dict())
      return records

    async def list_identity_hub_credentials(self, participant_context_id: str, identity_hub_identity_url: str, identity_hub_api_key: str):
      """Fetch the credentials currently stored in the participant's Identity Hub.
      Pure passthrough - the API key is used for this request only and never persisted."""
      url = f"{identity_hub_identity_url.rstrip('/')}/v1alpha/participants/{participant_context_id}/credentials"
      headers = {"x-api-key": identity_hub_api_key}
      logger.info(f"Listing Identity Hub credentials: GET {url}")

      async with httpx.AsyncClient(timeout=10) as client:
        try:
          r = await client.get(url, headers=headers)
        except httpx.RequestError as exc:
          raise HTTPException(status_code=502, detail={
            "list_credentials_error": f"Could not reach Identity Hub at {url}: {exc}. "
            "Note: this request is made by the hub backend - if it runs in Docker, "
            "'localhost' points at the backend container itself; use the Identity Hub's "
            "docker-network hostname instead.",
          })
        if r.status_code != 200:
          raise HTTPException(status_code=502, detail={"list_credentials_error": f"Identity Hub responded {r.status_code}: {r.text}"})
        return r.json()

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
        try:
          r = await client.post(url, headers=headers, json=body)
        except httpx.RequestError as exc:
          raise HTTPException(status_code=502, detail={
            "store_credential_error": f"Could not reach Identity Hub at {url}: {exc}. "
            "Note: this request is made by the hub backend - if it runs in Docker, "
            "'localhost' points at the backend container itself; use the Identity Hub's "
            "docker-network hostname instead.",
          })
        if r.status_code not in (204, 409):
          raise HTTPException(status_code=502, detail={"store_credential_error": f"Identity Hub responded {r.status_code}: {r.text}"})

    async def issue_and_store_vcs(self, ctx, participant_id: str | None = None, credential_types=SUPPORTED_CREDENTIAL_TYPES):
      """Bootstrap flow (kept for the API-key protected /issue endpoint and
      init-identity-hub): generate both credential types with default claims and,
      if an IH API key is provided in ctx, push them to the Identity Hub
      immediately."""
      await self.assert_membership_issuable()
      claims_by_type = {
        MEMBERSHIP_CREDENTIAL: build_membership_claims(participant_context_id=ctx.participant_context_id),
        DATAPROCESSOR_CREDENTIAL: build_dataprocessor_claims(DEFAULT_REGION, DEFAULT_PURPOSE),
      }
      vcs = await vc_generator_service.create_vc_set(GenerateVcRequest(
        connector_did=ctx.connector_did,
        participant_context_id=ctx.participant_context_id,
        vc_format="VC1_0_JWT",
        credential_types=list(credential_types),
        claims_by_type=claims_by_type,
      ))

      if ctx.identity_hub_api_key:
        for vc, _credential_type in vcs:
          vc_str = json.dumps(vc) if not isinstance(vc, str) else vc
          await self.push_to_identity_hub(
            vc_str, ctx.participant_context_id, ctx.identity_hub_identity_url, ctx.identity_hub_api_key)
      else:
        logger.info("No IH API key provided - generating VCs without pushing to Identity Hub")

      if participant_id:
        for vc_token, credential_type in vcs:
          vc_str = json.dumps(vc_token) if not isinstance(vc_token, str) else vc_token
          vc_hash = hashlib.sha256(vc_str.encode()).hexdigest()
          try:
            await async_postgres_service.create_issued_credential({
              "id": uuid4(),
              "participant_id": participant_id,
              "credential_type": credential_type,
              "credential_id": vc_id_of(vc_token),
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
