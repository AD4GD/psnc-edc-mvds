"""Provisions the Federated Catalog's own verifiable credentials.

The catalog is a DSP client: to fetch a catalog from a connector it runs the DCP
handshake and has to present its own VCs, exactly like any participant. They live in
the catalog's Identity Hub. Participants get theirs through the portal, but the
catalog has no portal user, so its credentials existed only because someone ran
init-identity-hub by hand. The hub is the dataspace authority and the issuer of record,
so it provisions them itself on startup - including the participant context that
holds them, via fc_identity_hub_service, when the Identity Hub has none.

Besides the participant credentials the catalog holds a FederatedCatalogCredential, which
makes connectors list every offer to it regardless of the access policy (see README).

De-duplication has to happen against the Identity Hub: issued_credentials requires a
participant row and the catalog has none, so the hub keeps no local record of what
the catalog holds.
"""
import asyncio
from datetime import datetime, timezone
import json
from typing import Iterable, List, Set

import httpx
from api.core.logging_config import setup_logging
from api.core.settings import FederatedCatalogSettings as FCS
from api.models.dto.requests import GenerateVcRequest
from api.services.app.vc_generator_service import (
    DATAPROCESSOR_CREDENTIAL,
    FEDERATED_CATALOG_CREDENTIAL,
    FEDERATED_CATALOG_CREDENTIAL_TYPES,
    MEMBERSHIP_CREDENTIAL,
    build_dataprocessor_claims,
    build_membership_claims,
    vc_generator_service,
)
from api.services.clients.fc_identity_hub_service import fc_identity_hub_service
from fastapi import HTTPException

from .vc_saver_service import vc_saver_service
from api.services.app.credential_renewal_service import due_for_renewal

logger = setup_logging()

BASE_CREDENTIAL_TYPE = "VerifiableCredential"
# Identity Hub VcStatus: only ISSUED credentials are usable in the handshake.
ISSUED_STATES = (500, "ISSUED")


class ParticipantContextMissing(Exception):
    """The catalog has no participant context in its Identity Hub yet."""


class FederatedCatalogCredentialService:
    async def list_credentials(self) -> List[dict]:
        """Credentials the catalog's Identity Hub currently holds."""
        context_url = (
            f"{FCS.identity_hub_identity_url.rstrip('/')}"
            f"/v1alpha/participants/{FCS.participant_context_id}"
        )
        headers = {"x-api-key": FCS.identity_hub_api_key}
        async with httpx.AsyncClient(timeout=10) as client:
            # The credentials listing answers 200 [] for a context that does not exist, so
            # only the context itself tells a missing one from one without credentials.
            context = await client.get(context_url, headers=headers)
            if context.status_code == 404:
                raise ParticipantContextMissing(FCS.participant_context_id)
            r = await client.get(f"{context_url}/credentials", headers=headers)

        if r.status_code == 404:
            raise ParticipantContextMissing(FCS.participant_context_id)
        if r.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail={"fc_credentials_list_error": f"Identity Hub responded {r.status_code}: {r.text}"},
            )
        return r.json() if r.text else []

    async def _list_credentials_provisioning(self) -> List[dict]:
        """Credentials the catalog holds, creating its participant context first if it
        has none. Kept out of `list_credentials` so the read-only admin endpoint stays
        read-only."""
        try:
            return await self.list_credentials()
        except ParticipantContextMissing:
            if not FCS.provision_participant_context:
                raise
            logger.info(
                f"Federated Catalog participant context '{FCS.participant_context_id}' is missing - provisioning it")
            await fc_identity_hub_service.ensure_participant_context()
            return await self.list_credentials()

    async def ensure_participant_context(self) -> None:
        await self._list_credentials_provisioning()

    async def generate(self, types: List[str]) -> list:
        """Signed credentials of the given types for the catalog, as (manifest, type)."""
        return await vc_generator_service.create_vc_set(GenerateVcRequest(
            connector_did=FCS.did,
            participant_context_id=FCS.participant_context_id,
            vc_format="VC1_0_JWT",
            credential_types=types,
            claims_by_type=self._claims_for(types),
        ), allowed_types=self.credential_types())

    async def ensure_credentials(self, force: bool = False) -> dict:
        """Issue the credential types the catalog is missing and push them to its Identity Hub."""
        credential_types = self.credential_types()
        present = self._present_types(await self._list_credentials_provisioning())
        missing = list(credential_types) if force else [
            t for t in credential_types if t not in present
        ]

        if not missing:
            logger.info(f"Federated Catalog already holds {sorted(present)} - nothing to issue")
            return {"issued": [], "already_present": sorted(present), "failed": []}

        logger.info(f"Issuing {missing} for the Federated Catalog ({FCS.did})")
        vcs = await self.generate(missing)

        issued, failed = [], []
        for vc, credential_type in vcs:
            vc_str = vc if isinstance(vc, str) else json.dumps(vc)
            try:
                await vc_saver_service.push_to_identity_hub(
                    vc_str,
                    FCS.participant_context_id,
                    FCS.identity_hub_identity_url,
                    FCS.identity_hub_api_key,
                )
                issued.append(credential_type)
            except Exception as exc:  # pylint: disable=W0718
                logger.error(f"Failed to push {credential_type} to the Federated Catalog Identity Hub: {exc}")
                failed.append({"credential_type": credential_type, "error": str(exc)})

        logger.info(f"Federated Catalog credentials: issued {issued}, already present {sorted(present)}, failed {len(failed)}")
        return {"issued": issued, "already_present": sorted(present), "failed": failed}

    async def ensure_on_startup(self) -> None:
        """Background startup issuance. Retries while the catalog's Identity Hub comes up."""
        if not FCS.issue_credentials_on_startup:
            logger.info("Federated Catalog credential issuance on startup is disabled")
            return

        for attempt in range(1, FCS.credentials_retries + 1):
            try:
                await self.ensure_credentials()
                return
            except ParticipantContextMissing:
                # Only reachable with provisioning disabled - otherwise ensure_credentials
                # creates the context rather than raising.
                logger.error(
                    f"Federated Catalog participant context '{FCS.participant_context_id}' does not exist in "
                    f"{FCS.identity_hub_identity_url} and provisioning is disabled - create it via "
                    f"init-identity-hub, then POST /fc/credentials"
                )
                return
            except Exception as exc:  # pylint: disable=W0718
                logger.warning(
                    f"Federated Catalog credential issuance attempt {attempt}/{FCS.credentials_retries} failed: {exc}")
                if attempt < FCS.credentials_retries:
                    await asyncio.sleep(FCS.credentials_retry_delay_seconds)

        logger.error(
            "Federated Catalog credentials not issued - the catalog cannot crawl connectors. "
            "Retry via POST /fc/credentials"
        )

    @staticmethod
    def credential_types() -> List[str]:
        return list(FCS.credential_types or FEDERATED_CATALOG_CREDENTIAL_TYPES)

    @staticmethod
    def _claims_for(credential_types: List[str]) -> dict:
        claims = {}
        for membership_type in (MEMBERSHIP_CREDENTIAL, FEDERATED_CATALOG_CREDENTIAL):
            if membership_type in credential_types:
                claims[membership_type] = build_membership_claims(
                    participant_context_id=FCS.participant_context_id)
        if DATAPROCESSOR_CREDENTIAL in credential_types:
            claims[DATAPROCESSOR_CREDENTIAL] = build_dataprocessor_claims(
                FCS.credential_region, FCS.credential_purpose)
        return claims

    def _present_types(self, credentials) -> Set[str]:
        """Credential types the catalog already holds in a usable state.

        An entry that cannot be parsed is ignored rather than treated as absent-and-broken:
        re-issuing on every restart would be worse than missing one.
        """
        present: Set[str] = set()
        for entry in credentials or []:
            if not isinstance(entry, dict):
                continue
            state = entry.get("state", entry.get("vcState"))
            if state is not None and state not in ISSUED_STATES:
                continue
            if due_for_renewal(entry, datetime.now(timezone.utc)):
                logger.warning(f"Federated Catalog credential {list(self._types_of(entry))} expires soon - renewing")
                continue
            present.update(t for t in self._types_of(entry) if t != BASE_CREDENTIAL_TYPE)
        return present

    @staticmethod
    def _types_of(entry: dict) -> Iterable[str]:
        """The credential's types, wherever this Identity Hub version nests them."""
        container = entry.get("verifiableCredential") or {}
        credential = container.get("credential") or entry.get("credential") or {}
        raw = credential.get("type") or entry.get("type") or []
        return [raw] if isinstance(raw, str) else [t for t in raw if isinstance(t, str)]


fc_credential_service = FederatedCatalogCredentialService()
