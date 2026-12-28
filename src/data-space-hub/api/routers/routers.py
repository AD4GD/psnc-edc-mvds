from api.routers.auth import router as auth_router
from api.routers.dataspace import router as dataspace_router, schemas_router
from api.routers.did import router as did_router
from api.routers.fc import router as fc_router
from api.routers.health import health_router
from api.routers.participant import router as participant_router
from api.routers.registration import router as registration_router
from api.routers.status_list import router as status_list_router
from api.routers.vc import router as vc_router
from fastapi import APIRouter, FastAPI

main_router = APIRouter(prefix="/api/v1")

main_router.include_router(health_router, tags=["Health"])
main_router.include_router(auth_router, tags=["Auth"])
main_router.include_router(participant_router, tags=["Participant"])
main_router.include_router(registration_router, tags=["Registration"])
main_router.include_router(status_list_router)
main_router.include_router(dataspace_router)
main_router.include_router(schemas_router)
main_router.include_router(vc_router, tags=["Verifiable Credentials"])
main_router.include_router(fc_router, tags=["Federated Catalog"])

public_router = APIRouter()
public_router.include_router(did_router, tags=["DID", "Public key"])