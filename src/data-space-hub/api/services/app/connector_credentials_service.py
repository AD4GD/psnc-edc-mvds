"""What a connector's Identity Hub holds, and ordering credentials into it, for the portal's connector screen.

The hub issues its own credentials and writes them to the Identity Hub; the Identity Hub orders the others from their
issuers. Nothing is stored here: the portal keeps the order between calls.
"""
import base64
import json
import time
from datetime import datetime, timezone
from typing import Iterable
from urllib.parse import quote, unquote, urlparse
from uuid import uuid4

import httpx
from api.core.dataspace_credentials import DATAPROCESSOR_CREDENTIAL, ISSUER_FORMAT, MEMBERSHIP_CREDENTIAL, DataspaceCredential
from api.core.logging_config import setup_logging
from api.core.settings import VerifiableCredentialsSettings as VCS_SETTINGS
from api.core.settings import VirtualConnectorSettings as VCS
from api.models.dto.requests import DeleteCredentialRequest, IdentityHubAccessRequest
from api.services.app.dataspace_service import dataspace_service
from api.services.app.status_list_service import bit_is_set, decode_list, status_list_service, status_list_url
from api.services.app.vc_generator_service import build_dataprocessor_claims, build_membership_claims
from api.services.app.vc_saver_service import vc_saver_service
from fastapi import HTTPException

logger = setup_logging()

IH_CREDENTIAL_ISSUED = 500
IH_REQUEST_STATES = {100: "CREATED", 200: "REQUESTING", 300: "REQUESTED", 400: "ERROR", 500: "ISSUED"}
STATUS_LIST_CACHE_SECONDS = 300  # the issuer's lists carry ttl 300000 ms
_TIMEOUT = 10

_status_lists: dict[str, tuple[float, bytes]] = {}


def identity_hub_access(connector, requested: IdentityHubAccessRequest) -> tuple[str, str]:
    """Managed connectors use the hub's own access and never the caller's address: the hub's key must not leave for a URL the user chose."""
    if connector.is_virtual:
        return VCS.identity_hub_identity_url, VCS.identity_hub_api_key
    if not (requested.identity_hub_identity_url and requested.identity_hub_api_key):
        raise HTTPException(status_code=422, detail="Identity Hub URL and API key are required for this connector")
    return requested.identity_hub_identity_url, requested.identity_hub_api_key


def _credential(entry: dict) -> dict:
    return (entry.get("verifiableCredential") or {}).get("credential") or {}


def _types(entry: dict) -> list[str]:
    types = _credential(entry).get("type") or []
    return [types] if isinstance(types, str) else types


def _parse(raw) -> datetime | None:
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")) if raw else None
    except ValueError:
        return None


def _issued_at(entry: dict) -> tuple:
    credential = _credential(entry)
    issued = _parse(credential.get("issuanceDate") or credential.get("validFrom")) or datetime.min.replace(tzinfo=timezone.utc)
    return issued, entry.get("createdAt") or 0


def by_type(entries: list, managed: Iterable[str]) -> dict[str, list[dict]]:
    """Credentials of the managed types grouped by type, newest first."""
    groups: dict[str, list[dict]] = {}
    for entry in entries or []:
        for credential_type in _types(entry):
            if credential_type in managed:
                groups.setdefault(credential_type, []).append(entry)
    return {t: sorted(group, key=_issued_at, reverse=True) for t, group in groups.items()}


async def _allowed_status_list(url: str) -> bool:
    """Only lists of the data space's issuers are fetched: the URL comes from a credential the holder controls."""
    issuers = {c.issuer for c in (await dataspace_service.description()).credentials}
    hosts = {unquote(i.removeprefix("did:web:").split(":")[0]) for i in issuers if i.startswith("did:web:")}
    return urlparse(url).scheme == "https" and urlparse(url).netloc in hosts


async def _status_list_bits(url: str) -> bytes | None:
    """The bitstring behind a status list URL, None when it cannot be read.

    shortcut: the list's signature is not verified, because the answer only labels a row; connectors verify it themselves.
    """
    cached = _status_lists.get(url)
    if cached and time.monotonic() - cached[0] < STATUS_LIST_CACHE_SECONDS:
        return cached[1]
    if not await _allowed_status_list(url):
        return None
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            response = await client.get(url)
        response.raise_for_status()
        payload = response.text.strip().split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        subject = (claims.get("vc") or claims)["credentialSubject"]
        bits = decode_list(subject["encodedList"])
    except (httpx.HTTPError, IndexError, KeyError, ValueError) as exc:
        logger.warning(f"Could not read status list {url}: {exc}")
        return None
    _status_lists[url] = (time.monotonic(), bits)
    return bits


async def listed_status(entry: dict) -> str | None:
    """'revoked' or 'suspended' when a bit of the credential's status lists is set, None when none is; 'unknown' when a list is unreadable."""
    unknown = False
    for status in _credential(entry).get("credentialStatus") or []:
        if status.get("type") != "BitstringStatusListEntry":
            continue
        url = status.get("statusListCredential")
        try:
            index = int(status["statusListIndex"])
        except (KeyError, TypeError, ValueError):
            unknown = True
            continue
        if url == status_list_url():  # the hub's own list is its table, not a fetch
            is_set = status.get("statusPurpose") == "revocation" and index in await status_list_service.revoked_indices()
        else:
            bits = await _status_list_bits(url) if url else None
            if bits is None:
                unknown = True
                continue
            is_set = bit_is_set(bits, index)
        if is_set:
            return "revoked" if status.get("statusPurpose") == "revocation" else "suspended"
    return "unknown" if unknown else None


async def credential_row(credential_type: str, entry: dict | None, now: datetime) -> dict:
    if entry is None:
        return {"type": credential_type, "state": "missing"}
    credential = _credential(entry)
    issuer = credential.get("issuer")
    expires = _parse(credential.get("expirationDate") or credential.get("validUntil"))
    listed = await listed_status(entry)
    if listed in ("revoked", "suspended"):
        state = listed
    elif entry.get("state") != IH_CREDENTIAL_ISSUED:
        state = "not_stored"
    elif expires and expires <= now:
        state = "expired"
    else:
        state = "valid"
    return {
        "type": credential_type,
        "state": state,
        "revocation_checked": listed != "unknown",
        "issuer": issuer.get("id") if isinstance(issuer, dict) else issuer,
        "issued_at": credential.get("issuanceDate") or credential.get("validFrom"),
        "expires_at": credential.get("expirationDate") or credential.get("validUntil"),
        "credential_id": credential.get("id"),
        "resource_id": entry.get("id"),
    }


class ConnectorCredentialsService:

    async def _managed(self) -> dict[str, DataspaceCredential]:
        """The types shown and ordered for the holder, by type."""
        return (await dataspace_service.description()).participant_credentials()

    async def state(self, connector, requested: IdentityHubAccessRequest) -> dict:
        url, key = identity_hub_access(connector, requested)
        entries = await vc_saver_service.list_identity_hub_credentials(connector.participant_context_id, url, key)
        managed = await self._managed()
        groups = by_type(entries, managed)
        now = datetime.now(timezone.utc)
        rows = []
        for credential_type in managed:
            group = groups.get(credential_type, [])
            row = await credential_row(credential_type, group[0] if group else None, now)
            row["older"] = [await credential_row(credential_type, e, now) for e in group[1:]]
            rows.append(row)
        return {"holder_did": connector.did, "credentials": rows}

    async def delete(self, connector, requested: DeleteCredentialRequest) -> dict:
        """Deletes one managed credential of the connector's own Identity Hub context."""
        url, key = identity_hub_access(connector, requested)
        entries = await vc_saver_service.list_identity_hub_credentials(connector.participant_context_id, url, key)
        managed = await self._managed()
        if not any(e.get("id") == requested.resource_id and managed.keys() & set(_types(e)) for e in entries):
            raise HTTPException(status_code=404, detail="Credential not found in this connector's Identity Hub")
        await self._delete_from_identity_hub(connector.participant_context_id, requested.resource_id, url, key)
        return {"deleted": requested.resource_id}

    @staticmethod
    async def _delete_from_identity_hub(participant_context_id: str, resource_id: str, url: str, key: str) -> None:
        r = await _identity_hub("DELETE", f"{url.rstrip('/')}/v1alpha/participants/{participant_context_id}/credentials/{quote(resource_id, safe='')}", key)
        if r.status_code not in (200, 204):
            raise HTTPException(status_code=502, detail={"credential_delete_error": f"Identity Hub responded {r.status_code}: {r.text}"})

    async def order(self, connector, participant, requested) -> list[dict]:
        managed = await self._managed()
        unknown = [t for t in requested.credential_types if t not in managed]
        if unknown:
            raise HTTPException(status_code=422, detail=f"Not used in this data space: {', '.join(unknown)}")
        url, key = identity_hub_access(connector, requested)
        entries = await vc_saver_service.list_identity_hub_credentials(connector.participant_context_id, url, key)
        results = []
        for credential_type in dict.fromkeys(requested.credential_types):
            try:
                if managed[credential_type].issued_by_hub:
                    await self._issue_from_hub(credential_type, connector, participant, requested.claims, url, key)
                    await self._remove_replaced(connector, by_type(entries, managed).get(credential_type, []), url, key)
                    results.append({"type": credential_type, "outcome": "issued"})
                else:
                    holder_pid = await self._request_from_issuer(connector.participant_context_id, managed[credential_type], url, key)
                    known = [_credential(e).get("id") for e in entries if credential_type in _types(e)]
                    results.append({"type": credential_type, "outcome": "requested", "holder_pid": holder_pid, "known_credential_ids": known})
            except HTTPException as exc:
                results.append({"type": credential_type, "outcome": "failed", "error": exc.detail})
        return results

    async def _remove_replaced(self, connector, previous: list[dict], url: str, key: str) -> None:
        """Policies read the claims of every credential the holder presents, so an old region or purpose left next to the
        new one fails an `eq` constraint. Removed from the Identity Hub only, not revoked."""
        for entry in previous:
            issuer = _credential(entry).get("issuer")
            if (issuer.get("id") if isinstance(issuer, dict) else issuer) != VCS_SETTINGS.vc_issuer_did:
                continue
            try:
                await self._delete_from_identity_hub(connector.participant_context_id, entry["id"], url, key)
            except HTTPException as exc:
                logger.warning(f"Replaced credential {entry['id']} stays in the Identity Hub of {connector.did}: {exc.detail}")

    @staticmethod
    async def _issue_from_hub(credential_type, connector, participant, declared, url, key) -> None:
        claims = {
            MEMBERSHIP_CREDENTIAL: lambda: build_membership_claims(participant),
            DATAPROCESSOR_CREDENTIAL: lambda: build_dataprocessor_claims(declared.region, declared.purpose),
        }[credential_type]()
        records = await vc_saver_service.generate_and_store(
            connector, [credential_type], {credential_type: claims}, participant_id=str(participant.id))
        await vc_saver_service.push_to_identity_hub(records[0]["credential_metadata"]["raw_vc"], connector.participant_context_id, url, key)

    @staticmethod
    async def _request_from_issuer(participant_context_id: str, credential: DataspaceCredential, url: str, key: str) -> str:
        holder_pid = str(uuid4())
        body = {
            "issuerDid": credential.issuer,
            "holderPid": holder_pid,
            "credentials": [{"format": ISSUER_FORMAT, "type": credential.type, "id": credential.schema_url}],
        }
        # The Location header of the answer points at http and drops /api/identity: the status is built from holderPid.
        r = await _identity_hub("POST", f"{url.rstrip('/')}/v1alpha/participants/{participant_context_id}/credentials/request", key, json=body)
        if r.status_code not in (200, 201, 202):
            raise HTTPException(status_code=502, detail={"credential_request_error": f"Identity Hub responded {r.status_code}: {r.text}"})
        return holder_pid

    async def order_status(self, connector, requested) -> list[dict]:
        url, key = identity_hub_access(connector, requested)
        entries = await vc_saver_service.list_identity_hub_credentials(connector.participant_context_id, url, key)
        return [await self._order_outcome(connector, order, entries, url, key) for order in requested.orders]

    @staticmethod
    async def _order_outcome(connector, order, entries: list, url: str, key: str) -> dict:
        """The credential list decides: a request an issuer rejected can end as ISSUED when the Identity Hub does not record rejections."""
        result = {"type": order.type, "holder_pid": order.holder_pid}
        known = set(order.known_credential_ids)
        arrived = [e for e in entries if order.type in _types(e) and _credential(e).get("id") not in known and e.get("state") == IH_CREDENTIAL_ISSUED]
        if arrived:
            return {**result, "outcome": "issued", **await credential_row(order.type, max(arrived, key=_issued_at), datetime.now(timezone.utc))}
        try:
            r = await _identity_hub("GET", f"{url.rstrip('/')}/v1alpha/participants/{connector.participant_context_id}/credentials/request/{order.holder_pid}", key)
        except HTTPException as exc:
            return {**result, "outcome": "failed", "error": exc.detail}
        if r.status_code != 200:
            return {**result, "outcome": "failed", "error": {"credential_request_error": f"Identity Hub responded {r.status_code}: {r.text}"}}
        request = r.json()
        state = request.get("status", request.get("state"))
        state = IH_REQUEST_STATES.get(state, state)
        if state in ("ERROR", "ISSUED"):
            reason = request.get("errorDetail") if state == "ERROR" else None
            return {**result, "outcome": "rejected", "reason": reason,
                    "also_known_as_missing": "alsoknownas" in (reason or "").lower(), "holder_did": connector.did}
        return {**result, "outcome": "pending"}


async def _identity_hub(method: str, url: str, key: str, **kwargs) -> httpx.Response:
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            return await client.request(method, url, headers={"x-api-key": key}, **kwargs)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail={"identity_hub_error": f"Could not reach Identity Hub at {url}: {exc}"})


connector_credentials_service = ConnectorCredentialsService()
