"""Every value the service reads from the environment."""
import os
from typing import Optional

import httpx

IP = "0.0.0.0"  # nosec
PORT = 4000  # nosec


def env_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "t", "yes", "y", "on"}


# ── streaming pass-through ────────────────────────────────────────────────────
PEEK_BYTES = 8 * 1024
READ_CHUNK_SIZE = 256 * 1024
# How many read chunks the async reader may have buffered ahead of the upload
# thread. Multi-tenant: one replica serves many participants, so this is per-pump,
# and the pump limit below is the cross-tenant bound.
PUMP_QUEUE_MAXSIZE = int(os.environ.get("PUMP_QUEUE_MAXSIZE", "16"))
# Max concurrent fetch+upload pumps. The rest wait in the background task queue
# (PUMP_QUEUE) - queued, never rejected. Re-evaluate with the tenant count.
PUMP_MAX_CONCURRENCY = int(os.environ.get("PUMP_MAX_CONCURRENCY", "4"))

# ── auth and CORS ─────────────────────────────────────────────────────────────
# The connector resolves the same value from its vault under
# `consumer-callback-api-key` when it delivers the callback.
EDC_API_KEY = os.environ.get("EDC_API_KEY", "password")

# CORS lives in the app, not the reverse proxy, so it behaves the same behind
# traefik and an OpenShift route.
CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "CORS_ALLOWED_ORIGINS",
        "http://consumer.dashboard.localhost,http://provider.dashboard.localhost",
    ).split(",")
    if o.strip()
]

# ── storage ───────────────────────────────────────────────────────────────────
DOWNLOAD_URL_TTL_SECONDS = int(os.environ.get("DOWNLOAD_URL_TTL_SECONDS", "300"))

# ~8 MiB multipart parts. multipart_threshold and multipart_chunksize are explicit.
MULTIPART_CHUNK_SIZE = 8 * 1024 * 1024
MULTIPART_THRESHOLD = 8 * 1024 * 1024

# ── provider leg ──────────────────────────────────────────────────────────────
# Read/write unbounded on purpose: the httpx default of 5 s on every phase kills
# long or slow transfers.
PROVIDER_HTTP_TIMEOUT = httpx.Timeout(connect=10.0, read=None, write=None, pool=10.0)

# ── resilience to provider-side breaks ────────────────────────────────────────
# A retry always restarts from byte zero: the connector's public API does not
# forward `Range` to the source and always answers 200 from the first byte.
PUMP_RETRY_MAX_ATTEMPTS = int(os.environ.get("PUMP_RETRY_MAX_ATTEMPTS", "3"))
PUMP_RETRY_BACKOFF_BASE_S = float(os.environ.get("PUMP_RETRY_BACKOFF_BASE_S", "1.0"))
PUMP_RETRY_BACKOFF_MAX_S = float(os.environ.get("PUMP_RETRY_BACKOFF_MAX_S", "30.0"))
# How long a failed attempt waits for its upload thread to abort the in-flight
# multipart. Bounded, so a wedged storage connection cannot hang the pump.
PUMP_UPLOAD_ABORT_WAIT_S = float(os.environ.get("PUMP_UPLOAD_ABORT_WAIT_S", "60.0"))

# The public API sends no Content-Length, so the only way to tell a complete file
# from a truncated one is a second fetch compared by size and sha256.
PUMP_VERIFY_AFTER_UPLOAD = env_bool(os.environ.get("PUMP_VERIFY_AFTER_UPLOAD"), default=True)
