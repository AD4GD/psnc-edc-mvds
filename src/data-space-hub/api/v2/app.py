"""API v2, mounted by api.main at /api/v2. It follows the PCSS Trust Framework and is the API
of the Data Space Portal (src/data-space-portal/API.md); v1 stays in place beside it."""
from api.v2.errors import register_error_handlers
from api.v2.profile import accession_agreement, profile
from api.v2.routers import applications, communities, credentials, dcp, governance, modules, participants, public, session, setup
from api.v2.services.catalogue import catalogue_follows
from fastapi import Depends, FastAPI

# A broken profile stops the hub at start-up rather than at the first request.
profile()
accession_agreement()

app = FastAPI(
    title="Data Space Hub API v2",
    description="The PCSS Trust Framework (PTF) API of the Data Space Hub, called by the Data Space Portal.",
    version="2",
)
register_error_handlers(app)
changes_participation = [Depends(catalogue_follows)]
app.include_router(public.router)
app.include_router(session.router)
app.include_router(applications.router)
app.include_router(setup.router, dependencies=changes_participation)
app.include_router(participants.router, dependencies=changes_participation)
app.include_router(credentials.router, dependencies=changes_participation)
app.include_router(governance.router, dependencies=changes_participation)
app.include_router(modules.delegation_router)
app.include_router(modules.access_router)
app.include_router(communities.router, dependencies=changes_participation)
app.include_router(dcp.router)
