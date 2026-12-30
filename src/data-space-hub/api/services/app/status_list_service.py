import base64
import gzip
from datetime import datetime, timedelta, timezone
from typing import Iterable
from uuid import UUID

from api.core.database import AsyncSessionLocal
from api.core.logging_config import setup_logging
from api.core.settings import KeyVaultSettings, ProjectSettings, VerifiableCredentialsSettings
from api.models.db import CredentialStatusEntry
from api.services.clients import async_postgres_service, vault_service
from sqlalchemy import select, update

logger = setup_logging()

STATUS_PURPOSE = "revocation"
# W3C minimum size (16 KB): enough entries that a set bit does not single out its holder.
STATUS_LIST_SIZE = 131072
# Verifiers cache the list themselves (connector: edc.iam.credential.revocation.cache.validity).
STATUS_LIST_JWT_VALIDITY = timedelta(days=1)


def status_list_url() -> str:
    return f"{ProjectSettings.app_url.rstrip('/')}/api/v1/status-lists/{STATUS_PURPOSE}"


def status_entry(index: int) -> dict:
    url = status_list_url()
    return {
        "id": f"{url}#{index}",
        "type": "BitstringStatusListEntry",
        "statusPurpose": STATUS_PURPOSE,
        "statusListIndex": str(index),
        "statusListCredential": url,
    }


def encode_list(revoked: Iterable[int], size: int = STATUS_LIST_SIZE) -> str:
    """Multibase base64url ('u') of the GZIP'd bitstring; bit 0 is the most significant bit of byte 0."""
    bits = bytearray(size // 8)
    for index in revoked:
        if not 0 <= index < size:
            raise ValueError(f"status index {index} outside the list (size {size})")
        bits[index // 8] |= 0x80 >> (index % 8)
    return "u" + base64.urlsafe_b64encode(gzip.compress(bytes(bits))).decode().rstrip("=")


def decode_list(encoded: str) -> bytes:
    """Inverse of encode_list."""
    if not encoded.startswith("u"):
        raise ValueError("status list is not multibase base64url")
    raw = encoded[1:]
    return gzip.decompress(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))


def bit_is_set(bits: bytes, index: int) -> bool:
    return index // 8 < len(bits) and bool(bits[index // 8] & (0x80 >> (index % 8)))


class StatusListService:

    def __init__(self):
        self.session_factory = AsyncSessionLocal

    async def allocate(self, credential_id: UUID, credential_type: str, holder_did: str) -> int:
        async with self.session_factory() as session:
            entry = CredentialStatusEntry(credential_id=credential_id, credential_type=credential_type, holder_did=holder_did)
            session.add(entry)
            await session.commit()
            await session.refresh(entry)
        if entry.status_index >= STATUS_LIST_SIZE:
            # shortcut: one list; a second list is needed past 131072 issued credentials.
            raise RuntimeError("Revocation status list is full")
        return entry.status_index

    async def revoke(self, credential_ids: Iterable[UUID] = (), holder_did: str | None = None) -> list[UUID]:
        """Sets the revocation bit; returns the ids of the credentials that changed state."""
        credential_ids = list(credential_ids)
        if not credential_ids and not holder_did:
            return []
        stmt = update(CredentialStatusEntry).where(CredentialStatusEntry.revoked_at.is_(None))
        stmt = stmt.where(CredentialStatusEntry.holder_did == holder_did) if holder_did else \
            stmt.where(CredentialStatusEntry.credential_id.in_(credential_ids))
        stmt = stmt.values(revoked_at=datetime.now(timezone.utc)).returning(CredentialStatusEntry.credential_id)
        async with self.session_factory() as session:
            revoked = list((await session.execute(stmt)).scalars().all())
            await session.commit()
        if revoked:
            await async_postgres_service.mark_issued_credentials_revoked(revoked)
        logger.info(f"Revoked {len(revoked)} credential(s) (holder={holder_did}, ids={len(credential_ids)})")
        return revoked

    async def list_entries(self, holder_did: str | None = None) -> list[CredentialStatusEntry]:
        stmt = select(CredentialStatusEntry).order_by(CredentialStatusEntry.status_index)
        if holder_did:
            stmt = stmt.where(CredentialStatusEntry.holder_did == holder_did)
        async with self.session_factory() as session:
            return list((await session.execute(stmt)).scalars().all())

    async def revoked_indices(self) -> list[int]:
        async with self.session_factory() as session:
            result = await session.execute(
                select(CredentialStatusEntry.status_index).where(CredentialStatusEntry.revoked_at.is_not(None)))
            return list(result.scalars().all())

    async def status_list_jwt(self) -> str:
        """The BitstringStatusListCredential as a JWT-VC (VC 1.1 `vc` claim), signed with the issuer key."""
        url = status_list_url()
        issuer = VerifiableCredentialsSettings.vc_issuer_did
        now = datetime.now(timezone.utc).replace(microsecond=0)
        vc = {
            "@context": ["https://www.w3.org/2018/credentials/v1"],
            "id": url,
            "type": ["VerifiableCredential", "BitstringStatusListCredential"],
            "issuer": issuer,
            "issuanceDate": now.isoformat().replace("+00:00", "Z"),
            "credentialSubject": {
                "id": f"{url}#list",
                "type": "BitstringStatusList",
                "statusPurpose": STATUS_PURPOSE,
                "encodedList": encode_list(await self.revoked_indices()),
            },
        }
        public_key = vault_service.get_public_key(KeyVaultSettings.key_name)
        claims = {"iss": issuer, "sub": url, "iat": int(now.timestamp()), "exp": int((now + STATUS_LIST_JWT_VALIDITY).timestamp()), "vc": vc}
        return await vault_service.make_jwt(claims, key_name=KeyVaultSettings.key_name,
                                            verification_method=f"{issuer}#key-{public_key['version']}")


status_list_service = StatusListService()
