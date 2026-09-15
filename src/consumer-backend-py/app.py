"""consumer-backend: assembly only.

Everything this module does is wire the pieces together - configuration lives in
`config.py`, the HTTP surface in `routes.py`, the transfer machinery in
`pump.py`. Keeping the entrypoint this thin is what lets the rest be imported
and tested without starting a server.
"""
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

# The generated /openapi.json and /docs are disabled: the single source of truth
# for this API is the frozen contract at src/consumer-backend-py/openapi.yaml
# (P3). Two auto-generated contracts would drift and mislead the client repo.
app = FastAPI(
    lifespan=lifespan,
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
)

# CORS handled by the app (see CORS_ALLOWED_ORIGINS in config.py). The
# middleware answers browser preflights itself, so an OPTIONS request never
# reaches a route and does not need X-Api-Key. Explicit origin list - no
# wildcard, unlike the connector's shared CORS, because these routes carry a
# secret-bearing key.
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
