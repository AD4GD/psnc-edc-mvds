"""API-key dependency guarding every route."""
import logging
from typing import Optional

from fastapi import Header, HTTPException

from config import EDC_API_KEY

logger = logging.getLogger(__name__)


async def require_api_key(x_api_key: Optional[str] = Header(default=None, alias="X-Api-Key")) -> None:
    if x_api_key != EDC_API_KEY:
        # Logged server-side only: the response is identical for a missing and a
        # wrong key, and never reveals whether a transferProcessId exists.
        if x_api_key is None:
            logger.warning("Auth rejected: request without X-Api-Key")
        else:
            logger.warning("Auth rejected: wrong X-Api-Key")
        raise HTTPException(
            status_code=401,
            detail={"code": "UNAUTHORIZED", "message": "missing or invalid X-Api-Key"},
        )
