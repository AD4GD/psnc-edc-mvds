from typing import Annotated

from api.core.dataspace_credentials import DataspaceDescription
from api.core.settings import OnboardingSettings
from api.services.app.dataspace_service import dataspace_service
from api.services.helper import require_admin_token
from fastapi import APIRouter, Body, Depends

router = APIRouter(prefix="/dataspace", tags=["Dataspace"])


@router.get("/credentials", summary="The data space: its credentials, trusted issuers, id and catalog role (public)")
async def get_dataspace():
    """Connectors and catalogs import `dataspaceId`, `catalogRole` and `trustedIssuers` from this address."""
    description = await dataspace_service.description()
    return {"profile": OnboardingSettings.mode, "default": await dataspace_service.is_default(), **description.to_public()}


@router.put("/credentials", summary="Change the data space's description (admin)", dependencies=[Depends(require_admin_token)])
async def update_dataspace(body: Annotated[DataspaceDescription, Body()]):
    """Replaces the whole description. Connectors keep what they imported until their admins import it again."""
    await dataspace_service.save(body)
    return await get_dataspace()


@router.delete("/credentials", summary="Go back to the default description of the profile (admin)", dependencies=[Depends(require_admin_token)])
async def reset_dataspace():
    await dataspace_service.reset()
    return await get_dataspace()
