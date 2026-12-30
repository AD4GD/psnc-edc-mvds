import re
import unicodedata
from typing import Optional
from uuid import UUID

SLUG_LENGTH = 40


def parse_id(value: str) -> Optional[UUID]:
    """Ids are UUIDs; anything else names nothing, which the caller reports as 404."""
    try:
        return UUID(value)
    except ValueError:
        return None


def slug(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name.replace("ł", "l").replace("Ł", "L")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower())[:SLUG_LENGTH].strip("-")
