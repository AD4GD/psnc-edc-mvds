"""Bitstring Status List v1.0 (https://www.w3.org/TR/vc-bitstring-status-list/), as core 10.6 requires."""
import base64
import gzip
from datetime import datetime
from typing import Iterable, Literal, Optional

from api.v2.credentials.dates import iso

StatusPurpose = Literal["revocation", "suspension"]

# The specification's minimum (16 KB), which keeps a single credential's status from being singled out.
MIN_SIZE = 131072


def encode(set_positions: Iterable[int], size: int = MIN_SIZE) -> str:
    """The encodedList of a list of `size` bits with the given positions set; position 0 is the
    most significant bit of the first byte."""
    if size < MIN_SIZE or size % 8:
        raise ValueError(f"A status list has at least {MIN_SIZE} bits, in whole bytes.")
    bits = bytearray(size // 8)
    for position in set_positions:
        if not 0 <= position < size:
            raise ValueError(f"Position {position} is outside the list of {size} bits.")
        bits[position // 8] |= 0x80 >> (position % 8)
    compressed = gzip.compress(bytes(bits), mtime=0)
    # Multibase: "u" marks base64url without padding.
    return "u" + base64.urlsafe_b64encode(compressed).rstrip(b"=").decode("ascii")


def decode(encoded_list: str) -> bytes:
    if not encoded_list.startswith("u"):
        raise ValueError("The encoded list is not base64url multibase.")
    data = encoded_list[1:]
    return gzip.decompress(base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)))


def is_set(bitstring: bytes, position: int) -> bool:
    return bool(bitstring[position // 8] & (0x80 >> (position % 8)))


def entry(list_url: str, purpose: StatusPurpose, index: int) -> dict:
    """The credentialStatus entry that points at position `index` of a status list."""
    return {
        "id": f"{list_url}#{index}",
        "type": "BitstringStatusListEntry",
        "statusPurpose": purpose,
        "statusListIndex": str(index),
        "statusListCredential": list_url,
    }


def status_list_credential(
    *, list_url: str, issuer_did: str, purpose: StatusPurpose, encoded_list: str, valid_from: datetime, valid_until: Optional[datetime] = None
) -> dict:
    """The unsigned BitstringStatusListCredential published at `list_url`."""
    credential = {
        "@context": ["https://www.w3.org/ns/credentials/v2"],
        "id": list_url,
        "type": ["VerifiableCredential", "BitstringStatusListCredential"],
        "issuer": issuer_did,
        "validFrom": iso(valid_from),
        "credentialSubject": {"id": f"{list_url}#list", "type": "BitstringStatusList", "statusPurpose": purpose, "encodedList": encoded_list},
    }
    if valid_until:
        credential["validUntil"] = iso(valid_until)
    return credential
