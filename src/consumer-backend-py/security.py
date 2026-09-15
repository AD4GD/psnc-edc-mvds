"""API-key dependency guarding every route."""
import logging
from typing import Optional

from fastapi import Header, HTTPException

from config import EDC_API_KEY

logger = logging.getLogger(__name__)


async def require_api_key(x_api_key: Optional[str] = Header(default=None, alias="X-Api-Key")) -> None:
    if x_api_key != EDC_API_KEY:
        # Server-side only: helps diagnose 401s (a client that has not set the
        # callback authKey/authCodeId, or a vault value that diverges from
        # EDC_API_KEY). The response itself is identical for missing and wrong
        # keys and never reveals whether a transferProcessId is known.
        if x_api_key is None:
            logger.warning("Auth rejected: request without X-Api-Key")
        else:
            logger.warning("Auth rejected: wrong X-Api-Key")
        raise HTTPException(
            status_code=401,
            detail={"code": "UNAUTHORIZED", "message": "missing or invalid X-Api-Key"},
        )
