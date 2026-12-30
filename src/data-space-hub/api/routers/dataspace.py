from typing import Annotated

from api.core.credential_schemas import credential_schema
from api.core.dataspace_credentials import DataspaceDescription
from api.core.settings import OnboardingSettings
from api.services.app.dataspace_service import dataspace_service
from api.services.helper import require_admin_token
from fastapi import APIRouter, Body, Depends, HTTPException

router = APIRouter(prefix="/dataspace", tags=["Dataspace"])
schemas_router = APIRouter(prefix="/schemas", tags=["Dataspace"])


@router.get("/credentials", summary="The data space: its credentials, trusted issuers, id and catalog role (public)")
async def get_dataspace():
    """Connectors and catalogs import `dataspaceId`, `catalogRole` and `trustedIssuers` from this address."""
    description = await dataspace_service.description()
    return {"profile": OnboardingSettings.mode, "default": await dataspace_service.is_default(), **description.to_public()}


@router.put("/credentials", summary="Change the data space's description (admin)", dependencies=[Depends(require_admin_token)])
async def update_dataspace(body: Annotated[DataspaceDescription, Body()]):
    """Replaces the whole description. Connectors keep what they imported until they import it again, the catalog until PUT /fc/dataspace."""
    await dataspace_service.save(body)
    return await get_dataspace()


@router.delete("/credentials", summary="Go back to the default description of the profile (admin)", dependencies=[Depends(require_admin_token)])
async def reset_dataspace():
    await dataspace_service.reset()
    return await get_dataspace()


@schemas_router.get("/{credential_type}", summary="JSON Schema of a credential the hub issues (public)")
def get_credential_schema(credential_type: str):
    schema = credential_schema(credential_type)
    if schema is None:
        raise HTTPException(status_code=404, detail="The hub does not issue this credential")
    return schema
