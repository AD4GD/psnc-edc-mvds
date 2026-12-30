import asyncio
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

from api.core.dataspace_credentials import DEFAULT_PURPOSE, DEFAULT_REGION
from api.core.logging_config import setup_logging
from api.core.settings import VerifiableCredentialsSettings as VCS_SETTINGS
from api.core.settings import VirtualConnectorSettings as VCS
from api.services.app.vc_generator_service import (
    DATAPROCESSOR_CREDENTIAL,
    MEMBERSHIP_CREDENTIAL,
    SUPPORTED_CREDENTIAL_TYPES,
    build_dataprocessor_claims,
    build_membership_claims,
)
from api.services.clients import async_postgres_service

logger = setup_logging()

ISSUED_STATES = (500, "ISSUED")


def virtual_connector_credential_types() -> list[str]:
    """Types the hub issues to managed (virtual) tenants; empty where another issuer covers them (SAGE)."""
    return list(SUPPORTED_CREDENTIAL_TYPES if VCS.credential_types is None else VCS.credential_types)


def _credential(entry: dict) -> dict:
    container = entry.get("verifiableCredential") or {}
    return container.get("credential") or entry.get("credential") or {}


def expiration_of(entry: dict) -> Optional[datetime]:
    raw = _credential(entry).get("expirationDate") or _credential(entry).get("validUntil")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None


def due_for_renewal(entry: dict, now: datetime) -> bool:
    expires = expiration_of(entry)
    return expires is not None and expires - now <= timedelta(days=VCS_SETTINGS.renew_before_days)


def held_types(entries: Iterable[dict], now: datetime) -> set[str]:
    """Types the holder has in a usable state and not about to expire, issued by this hub."""
    held = set()
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        state = entry.get("state", entry.get("vcState"))
        if state is not None and state not in ISSUED_STATES:
            continue
        credential = _credential(entry)
        issuer = credential.get("issuer")
        issuer = issuer.get("id") if isinstance(issuer, dict) else issuer
        if issuer and issuer != VCS_SETTINGS.vc_issuer_did:
            continue
        if due_for_renewal(entry, now):
            continue
        types = credential.get("type") or []
        held.update([types] if isinstance(types, str) else types)
    return held


class CredentialRenewalService:
    """Re-issues hub credentials before they expire, for the holders whose Identity Hub the hub manages:
    the Federated Catalog and the virtual connector's tenants. External connectors renew themselves."""

    async def renew_virtual_connectors(self) -> dict:
        from api.services.app.vc_saver_service import vc_saver_service  # import cycle with vc_saver_service

        types = virtual_connector_credential_types()
        renewed, failed = {}, {}
        if not types:
            return {"renewed": renewed, "failed": failed}
        now = datetime.now(timezone.utc)
        for connector in await async_postgres_service.list_virtual_connectors():
            try:
                entries = await vc_saver_service.list_identity_hub_credentials(
                    connector.participant_context_id, VCS.identity_hub_identity_url, VCS.identity_hub_api_key)
                due = [t for t in types if t not in held_types(entries, now)]
                if not due:
                    continue
                participant = await async_postgres_service.get_participant(connector.participant_id)
                claims = {MEMBERSHIP_CREDENTIAL: build_membership_claims(participant)}
                if DATAPROCESSOR_CREDENTIAL in due:
                    claims[DATAPROCESSOR_CREDENTIAL] = await self._last_dataprocessor_claims(connector)
                records = await vc_saver_service.generate_and_store(
                    connector, due, claims, participant_id=str(connector.participant_id))
                for record in records:
                    await vc_saver_service.push_to_identity_hub(
                        record["credential_metadata"]["raw_vc"], connector.participant_context_id,
                        VCS.identity_hub_identity_url, VCS.identity_hub_api_key)
                # shortcut: the expiring credential stays in the IH until it expires; delete it once the IH
                # stops skipping expired credentials in presentations.
                renewed[connector.participant_context_id] = due
                logger.warning(f"Renewed {due} for virtual connector {connector.participant_context_id}")
            except Exception as exc:  # pylint: disable=W0718
                failed[connector.participant_context_id] = str(exc)
                logger.error(f"Credential renewal failed for virtual connector {connector.participant_context_id}: {exc}")
        return {"renewed": renewed, "failed": failed}

    @staticmethod
    async def _last_dataprocessor_claims(connector) -> dict:
        """The user declared region/purpose when the credential was first issued; keep them."""
        records = await async_postgres_service.list_issued_credentials(participant_id=str(connector.participant_id))
        for record in sorted(records, key=lambda r: r.issued_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True):
            metadata = record.credential_metadata or {}
            claims = metadata.get("claims") or {}
            if record.credential_type == DATAPROCESSOR_CREDENTIAL and claims.get("region") and claims.get("purpose"):
                return build_dataprocessor_claims(claims["region"], claims["purpose"])
        return build_dataprocessor_claims(DEFAULT_REGION, DEFAULT_PURPOSE)

    async def run_once(self) -> None:
        from api.services.app.fc_credential_service import fc_credential_service

        try:
            await fc_credential_service.ensure_credentials()
        except Exception as exc:  # pylint: disable=W0718
            logger.error(f"Federated Catalog credential renewal failed: {exc}")
        await self.renew_virtual_connectors()

    async def run_forever(self) -> None:
        interval = timedelta(hours=VCS_SETTINGS.renewal_interval_hours).total_seconds()
        while True:
            await asyncio.sleep(interval)
            await self.run_once()


credential_renewal_service = CredentialRenewalService()
