"""Tunables and deployment configuration, all read from the environment.

Every constant the service reads from `os.environ` lives here, so a deployment
question ("what can I set?") has one answer and one file. Nothing in here does
I/O or imports another module of this app - it is the bottom of the dependency
graph.
"""
import os
from typing import Optional

import httpx

IP = "0.0.0.0"  # nosec
PORT = 4000  # nosec


def env_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "t", "yes", "y", "on"}


# ── streaming pass-through (S1 / S2) ──────────────────────────────────────────
# S1 keeps the pass-through bounded: the provider read is pipelined into the
# upload, so memory no longer grows with file size. S2 adds the background task
# registry; the pump limits move from the HTTP handler to the worker queue.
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
# API key for every route (P3: X-Api-Key; the value is deployment-specific and
# deliberately not part of the contract). The connector resolves the same value
# from its vault when delivering the callback (authCodeId consumer-callback-api-key,
# seeded by bin/vault-init-unseal.sh). Default matches the connector management
# key of this stack.
EDC_API_KEY = os.environ.get("EDC_API_KEY", "password")

# Browser origins allowed to call this API cross-origin. CORS lives in the app,
# not in a reverse proxy, so it behaves the same behind traefik (dev) and an
# OpenShift route (prod). Only needed when a browser calls from another origin;
# server-side (BFF) or same-origin calls need no CORS at all. The list is the
# deployment configuration: extend it with the real frontend origin.
CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "CORS_ALLOWED_ORIGINS",
        "http://consumer.dashboard.localhost,http://provider.dashboard.localhost",
    ).split(",")
    if o.strip()
]

# ── storage (S0 / S4) ─────────────────────────────────────────────────────────
# Presigned GET lifetime. Short and explicit, the redirect sends Cache-Control: no-store)
DOWNLOAD_URL_TTL_SECONDS = int(os.environ.get("DOWNLOAD_URL_TTL_SECONDS", "300"))

# ~8 MiB multipart parts. multipart_threshold and multipart_chunksize are explicit.
MULTIPART_CHUNK_SIZE = 8 * 1024 * 1024
MULTIPART_THRESHOLD = 8 * 1024 * 1024

# ── provider leg ──────────────────────────────────────────────────────────────
# Explicit provider timeout: connect/pool bounded, read/write unbounded. The
# stock httpx default (5 s on every phase) kills long or slow transfers.
PROVIDER_HTTP_TIMEOUT = httpx.Timeout(connect=10.0, read=None, write=None, pool=10.0)

# ── S6 resilience (DEM-704) ───────────────────────────────────────────────────
# A broken provider leg - connection reset, connector restart, a source killed
# mid-stream - must not fail the transfer: it is re-fetched with backoff until
# it goes through, and the user's download (now from RustFS via a presigned URL,
# S4) never sees the break.
#
# Retry always restarts from byte zero: the connector's public API neither
# forwards `Range` to the source nor propagates a partial status, the response
# is always 200 from the first byte (established by the L3a experiment).
# Do NOT "fix" this by adding a Range header here - resuming mid-file needs a
# connector change tracked in the deferred W4a/L3b tickets.
PUMP_RETRY_MAX_ATTEMPTS = int(os.environ.get("PUMP_RETRY_MAX_ATTEMPTS", "3"))
PUMP_RETRY_BACKOFF_BASE_S = float(os.environ.get("PUMP_RETRY_BACKOFF_BASE_S", "1.0"))
PUMP_RETRY_BACKOFF_MAX_S = float(os.environ.get("PUMP_RETRY_BACKOFF_MAX_S", "30.0"))
# How long a failed attempt waits for its upload thread to finish aborting the
# in-flight multipart before the next attempt starts. Bounded, because a wedged
# connection to storage must not hang the pump forever - but generous.
PUMP_UPLOAD_ABORT_WAIT_S = float(os.environ.get("PUMP_UPLOAD_ABORT_WAIT_S", "60.0"))

# Silent-truncation detection. The public API sends no Content-Length
# , and a size probe is deferred, so the only way
# the backend can tell a complete file from a truncated one is to fetch it
# again and compare byte count + sha256. Disable only when the extra provider traffic matters
# more than the risk of a truncated object being accepted as complete.
PUMP_VERIFY_AFTER_UPLOAD = env_bool(os.environ.get("PUMP_VERIFY_AFTER_UPLOAD"), default=True)
