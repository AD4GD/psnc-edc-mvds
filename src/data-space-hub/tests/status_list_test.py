"""Revocation status list: what the hub signs must decode the way EDC's BitString parser reads it."""
import base64
import gzip
from unittest.mock import AsyncMock, patch

import pytest

from api.models.dto.requests import GenerateVcRequest
from api.services.app.status_list_service import STATUS_LIST_SIZE, encode_list, status_entry, status_list_service
from api.services.app.vc_generator_service import MEMBERSHIP_CREDENTIAL, vc_generator_service
from api.services.app.vc_saver_service import vc_id_of


def decode_like_edc(encoded: str) -> bytes:
    """Mirrors org.eclipse.edc...BitString.Parser: multibase 'u' + base64url, GZIP, left-to-right bits."""
    assert encoded.startswith("u")
    raw = encoded[1:]
    return gzip.decompress(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))


def bit(bits: bytes, index: int) -> bool:
    return bool(bits[index // 8] & (0x80 >> (index % 8)))


def test_encode_list_sets_exactly_the_revoked_bits():
    revoked = {0, 7, 8, 42, STATUS_LIST_SIZE - 1}
    bits = decode_like_edc(encode_list(revoked))

    assert len(bits) * 8 == STATUS_LIST_SIZE
    assert {i for i in range(STATUS_LIST_SIZE) if bit(bits, i)} == revoked


def test_encode_list_rejects_an_index_outside_the_list():
    with pytest.raises(ValueError):
        encode_list([STATUS_LIST_SIZE])


def test_status_entry_points_at_the_public_list():
    entry = status_entry(5)

    assert entry["type"] == "BitstringStatusListEntry"
    assert entry["statusPurpose"] == "revocation"
    assert entry["statusListIndex"] == "5"
    assert entry["statusListCredential"].endswith("/api/v1/status-lists/revocation")
    assert entry["id"] == entry["statusListCredential"] + "#5"


@pytest.fixture
def vault():
    with patch("api.services.app.vc_generator_service.vault_service") as vault:
        vault.get_public_key.return_value = {"version": 1}
        vault.make_jwt = AsyncMock(return_value="header.payload.signature")
        yield vault


@pytest.mark.asyncio
async def test_issued_vc_carries_its_status_entry(vault):
    with patch("api.services.app.vc_generator_service.status_list_service.allocate", AsyncMock(return_value=42)) as allocate:
        vcs = await vc_generator_service.create_vc_set(GenerateVcRequest(
            connector_did="did:web:holder", participant_context_id="holder", vc_format="VC1_0_JWT",
            credential_types=[MEMBERSHIP_CREDENTIAL], claims_by_type={MEMBERSHIP_CREDENTIAL: {"name": "x"}},
        ))

    manifest, _ = vcs[0]
    vc_id = vc_id_of(manifest)
    allocate.assert_awaited_once()
    assert str(allocate.await_args.args[0]) == vc_id
    assert allocate.await_args.args[2] == "did:web:holder"

    stored = manifest["verifiableCredentialContainer"]["credential"]["credentialStatus"]
    assert stored == [{"id": status_entry(42)["id"], "type": "BitstringStatusListEntry",
                       "additionalProperties": {k: v for k, v in status_entry(42).items() if k not in ("id", "type")}}]

    signed = vault.make_jwt.await_args.args[0]["vc"]
    assert signed["credentialStatus"] == status_entry(42)


@pytest.mark.asyncio
async def test_status_list_credential_encodes_the_revoked_indices():
    with patch("api.services.app.status_list_service.vault_service") as vault, \
            patch.object(status_list_service, "revoked_indices", AsyncMock(return_value=[3])):
        vault.get_public_key.return_value = {"version": 2}
        vault.make_jwt = AsyncMock(return_value="jwt")

        assert await status_list_service.status_list_jwt() == "jwt"

    claims = vault.make_jwt.await_args.args[0]
    vc = claims["vc"]
    assert vc["type"] == ["VerifiableCredential", "BitstringStatusListCredential"]
    assert vc["credentialSubject"]["statusPurpose"] == "revocation"
    bits = decode_like_edc(vc["credentialSubject"]["encodedList"])
    assert bit(bits, 3) and not bit(bits, 2) and not bit(bits, 4)
    assert vault.make_jwt.await_args.kwargs["verification_method"].endswith("#key-2")
