from api.core.dataspace_credentials import dataspace_credentials
from api.core.settings import OnboardingSettings
from fastapi import APIRouter

router = APIRouter(prefix="/dataspace", tags=["Dataspace"])


@router.get("/credentials", summary="Credentials used in this data space: type, issuer, holder and declared claims (public)")
def list_dataspace_credentials():
    return {"profile": OnboardingSettings.mode, "credentials": [c.to_dict() for c in dataspace_credentials()]}
