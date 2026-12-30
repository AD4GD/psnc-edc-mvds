import asyncio
from contextlib import asynccontextmanager

from api.core.database import AsyncSessionLocal
from api.core.logging_config import setup_logging
from api.core.settings import ProjectSettings, PtfSettings
from api.middleware.error_handlers import register_exception_handlers
from api.routers.routers import main_router, public_router
from api.services.app.fc_credential_service import fc_credential_service
from api.services.app.credential_renewal_service import credential_renewal_service
from api.services.clients import vault_service
from api.services.clients.vault_init import initialize_vault
from api.v2.app import app as api_v2
from api.v2.identities import ensure_keys
from api.v2.services import maintenance
from api.v2.services.catalogue import get_catalogue
from api.v2.services.hosting import get_hosting
from api.v2.services.providers import get_mailer
from api.v2.wallets import get_wallets
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

logger = setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    if (ProjectSettings.is_skip_init == False):
        logger.info("Initializing Vault...")
        try:
            summary = initialize_vault(create_default_keys=True)
            ensure_keys()
            logger.info(f"Vault initialized: {summary}")
        except Exception as e:
            logger.error(f"Vault initialization failed: {e}")
            # Decide if you want to fail fast or continue
            raise

        # Check health
        if vault_service.health():
            logger.info("✅ Vault is healthy and ready")
        else:
            logger.warning("⚠️  Vault health check failed")

    # Backgrounded: the catalog's Identity Hub boots slower than the hub, and issuance
    # being unavailable must not keep the API from serving.
    background = [
        asyncio.create_task(fc_credential_service.ensure_on_startup()),
        asyncio.create_task(credential_renewal_service.run_forever()),
    ]
    if PtfSettings.retry_minutes > 0:
        recurring = maintenance.run_forever(AsyncSessionLocal, get_wallets(), get_hosting(), get_mailer(), get_catalogue())
        background.append(asyncio.create_task(recurring))

    yield

    # Shutdown
    for task in background:
        task.cancel()
    logger.info("Application shutting down")


app = FastAPI(
    title=ProjectSettings.service_name,
    # docs_url=None,
    # redoc_url=None,
    # openapi_url=None,
    description="Registration Service for Data Space",
    version=ProjectSettings.service_version,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_origins=["*"],
)

register_exception_handlers(app)

app.include_router(main_router)
app.mount("/api/v2", api_v2)
app.include_router(public_router)
