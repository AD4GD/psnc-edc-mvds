"""Assembly only, so the rest can be imported and tested without a server."""
import logging
import os

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import CORS_ALLOWED_ORIGINS, IP, PORT
from routes import router
from worker import lifespan

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Generated /openapi.json and /docs are off: openapi.yaml is the single source of
# truth, and a second generated contract would drift from it.
app = FastAPI(
    lifespan=lifespan,
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
)

# The middleware answers preflights itself, so an OPTIONS request never reaches a
# route and needs no X-Api-Key. No wildcard: these routes carry a secret.
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Api-Key", "Accept", "Origin"],
    allow_credentials=False,
    max_age=600,
)

app.include_router(router)


if __name__ == "__main__":
    if not os.path.exists("data"):
        os.makedirs("data")
    uvicorn.run("app:app", host=IP, port=PORT, reload=False)
