import asyncio
import datetime
import json
import logging
import mimetypes
import os
import posixpath
import re
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional
from urllib.parse import parse_qsl, urlencode, urlparse

import boto3
import filetype
import httpx
import uvicorn
from boto3.s3.transfer import TransferConfig
from botocore.client import Config
from botocore.exceptions import ClientError
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

IP = "0.0.0.0"  # nosec
PORT = 4000  # nosec

# ── tunables (S1 / S2) ────────────────────────────────────────────────────────
# S1 keeps the pass-through bounded: the provider read is pipelined into the
# upload, so memory no longer grows with file size. S2 adds the background task
# registry; the pump limits move from the HTTP handler to the worker queue.
PEEK_BYTES = 8 * 1024
READ_CHUNK_SIZE = 256 * 1024
# How many read chunks the async reader may have buffered ahead of the upload
# thread. Backpressure (queue full) pauses the provider fetch, it never drops
# data. Multi-tenant: one replica serves many participants, so this is per-pump,
# and the pump limit below is the cross-tenant bound.
PUMP_QUEUE_MAXSIZE = int(os.environ.get("PUMP_QUEUE_MAXSIZE", "16"))
# Max concurrent fetch+upload pumps. The rest wait in the background task queue
# (PUMP_QUEUE) - queued, never rejected. Re-evaluate with the tenant count:
# streaming decouples memory from file size, not from the number of concurrent
# transfers.
PUMP_MAX_CONCURRENCY = int(os.environ.get("PUMP_MAX_CONCURRENCY", "4"))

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

# Presigned GET lifetime. Short and explicit, the redirect sends Cache-Control: no-store)
DOWNLOAD_URL_TTL_SECONDS = int(os.environ.get("DOWNLOAD_URL_TTL_SECONDS", "300"))

# ~8 MiB multipart parts (S0: RustFS multipart confirmed). multipart_threshold
# and multipart_chunksize are explicit so a small file takes the single-put path
# and a large one is streamed as bounded 8 MiB parts; s3transfer caps its own
# in-memory part buffers via max_in_memory_upload_chunks (default 10), so peak
# RAM is ~10+5 parts * 8 MiB regardless of file size.
MULTIPART_CHUNK_SIZE = 8 * 1024 * 1024
MULTIPART_THRESHOLD = 8 * 1024 * 1024

# Explicit provider timeout: connect/pool bounded, read/write unbounded. The
# stock httpx default (5 s on every phase) kills long or slow transfers.
PROVIDER_HTTP_TIMEOUT = httpx.Timeout(connect=10.0, read=None, write=None, pool=10.0)

_TRANSFER_CONFIG = TransferConfig(
    multipart_threshold=MULTIPART_THRESHOLD,
    multipart_chunksize=MULTIPART_CHUNK_SIZE,
    max_concurrency=4,
)

_EOF = object()


class _UploadAborted(Exception):
    """Raised while reading from the provider when the upload already failed."""


class _StreamingBody:
    """Synchronous, non-seekable file-like adapter over an async byte queue.

    Bridges the async httpx reader to boto3's `upload_fileobj`, which runs in a
    thread. It deliberately offers only `read`/`readable` (no `seek`/`tell`), so
    s3transfer picks `UploadNonSeekableInputManager` and streams bounded parts
    instead of buffering the whole object. `read(n)` blocks until `n` bytes are
    available or the stream ends, and propagates a reader-side failure as an
    exception - which makes s3transfer abort an in-flight multipart upload.
    """

    def __init__(self, queue: asyncio.Queue, loop: asyncio.AbstractEventLoop):
        self._queue = queue
        self._loop = loop
        self._buffer = b""
        self._eof = False
        self.error: Optional[BaseException] = None
        self.total = 0

    def readable(self):
        return True

    def _pull(self) -> bytes:
        if self.error is not None:
            raise self.error
        if self._eof:
            return b""
        item = asyncio.run_coroutine_threadsafe(self._queue.get(), self._loop).result()
        # The reader may fail while we were blocked on get(): re-check after
        # the wake-up, otherwise a clean EOF that follows an error would be
        # mistaken for a complete stream and the multipart upload completed
        # with a truncated object instead of being aborted.
        if self.error is not None:
            raise self.error
        if item is _EOF:
            self._eof = True
            return b""
        return item

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = 1 << 40
        while len(self._buffer) < size:
            chunk = self._pull()
            if not chunk:
                break
            self._buffer += chunk
        out = self._buffer[:size]
        self._buffer = self._buffer[len(out):]
        self.total += len(out)
        return out


async def _queue_put(queue: asyncio.Queue, item, abort_check) -> None:
    """Put one item, pausing the reader when the queue is full (backpressure).

    `abort_check()` returning True means the upload already failed, so nobody
    will drain the queue - stop instead of waiting for a consumer that is gone.
    """
    while True:
        if abort_check():
            raise _UploadAborted()
        try:
            queue.put_nowait(item)
            return
        except asyncio.QueueFull:
            await asyncio.sleep(0.001)


INTERNAL_QUERY_PARAM_KEYS = {
    "requester",
    "requesterparticipant",
    "requestedby",
    "participant",
    "folder",
}


class DataAddressProperties(BaseModel):
    type: str = Field(..., alias="https://w3id.org/edc/v0.0.1/ns/type")
    endpoint: str = Field(..., alias="https://w3id.org/edc/v0.0.1/ns/endpoint")
    auth_type: str = Field(..., alias="https://w3id.org/edc/v0.0.1/ns/authType")
    endpoint_type: str = Field(..., alias="https://w3id.org/edc/v0.0.1/ns/endpointType")
    authorization: str = Field(..., alias="https://w3id.org/edc/v0.0.1/ns/authorization")


class DataAddress(BaseModel):
    properties: DataAddressProperties


class CallbackAddress(BaseModel):
    uri: str
    events: List[str]
    transactional: bool
    auth_key: Optional[str] = Field(None, alias="authKey")
    auth_code_id: Optional[str] = Field(None, alias="authCodeId")


class Payload(BaseModel):
    transfer_process_id: str = Field(..., alias="transferProcessId")
    callback_addresses: List[CallbackAddress] = Field(..., alias="callbackAddresses")
    asset_id: str = Field(..., alias="assetId")
    type: str
    contract_id: str = Field(..., alias="contractId")
    data_address: DataAddress = Field(..., alias="dataAddress")


class TransferProcessStarted(BaseModel):
    id: str
    at: int
    payload: Payload
    type: str


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_error(exc: Exception) -> str:
    """Human-readable error for the status endpoint.

    Never includes anything from `dataAddress` (the provider token must not leak
    into a response); a type plus a short message is enough to branch on.
    """
    text = str(exc)
    if len(text) > 500:
        text = text[:500]
    return f"{type(exc).__name__}: {text}"


class TaskState(str, Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass
class TransferTask:
    """One pump job in the in-memory registry (S2).

    Single replica assumed - the in-memory registry dies with the process, so at
    scale this becomes Redis or a table. Keyed (tenant, transferProcessId).
    """

    tenant: str
    transfer_process_id: str
    state: TaskState = TaskState.QUEUED
    bytes_transferred: int = 0
    total_bytes: Optional[int] = None
    object_key: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str = field(default_factory=_now_iso)
    updated_at: str = field(default_factory=_now_iso)
    # Context captured by the callback before the task is enqueued.
    transfer_process: object = None
    proxy_path: str = ""
    proxy_query_params: list = field(default_factory=list)
    requester_folder: str = ""
    _progress_lock: object = field(default_factory=threading.Lock, repr=False)

    def _touch(self) -> None:
        self.updated_at = _now_iso()

    def fail(self, code: str, message: str) -> None:
        self.state = TaskState.FAILED
        self.error_code = code
        self.error_message = message
        # No object exists on failure (the multipart was aborted), so the key
        # must not be reported as if it did.
        self.object_key = None
        self._touch()

    def add_progress(self, delta: int) -> None:
        """Progress callback for `upload_fileobj`: receives per-read deltas."""
        with self._progress_lock:
            self.bytes_transferred += delta
        self._touch()

    async def run(self) -> None:
        self.state = TaskState.RUNNING
        self._touch()
        try:
            await _pump_transfer(
                self,
                self.transfer_process,
                self.proxy_path,
                self.proxy_query_params,
                self.requester_folder,
            )
            self.state = TaskState.COMPLETED
            self._touch()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a pump failure is a FAILED job
            self.fail("PUMP_ERROR", _safe_error(exc))

    def to_status(self) -> dict:
        error = None
        if self.state == TaskState.FAILED:
            error = {"code": self.error_code, "message": self.error_message}
        return {
            "transferProcessId": self.transfer_process_id,
            "participantId": self.tenant,
            "state": self.state.value,
            "bytesTransferred": self.bytes_transferred,
            "totalBytes": self.total_bytes,
            "objectKey": self.object_key,
            "error": error,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }


class TransferRegistry:
    """In-memory registry of pump jobs, keyed `(tenant, transferProcessId)`.

    The tenant dimension exists from day one so multi-tenancy later is not a
    breaking change; today it is the participant folder and dedup runs within it.
    `transferProcessId` is globally unique, so the status route looks it up by id
    alone.
    """

    def __init__(self):
        self._tasks: dict[tuple[str, str], TransferTask] = {}
        self._by_tpid: dict[str, TransferTask] = {}
        self._lock = asyncio.Lock()

    async def get_or_create(self, tenant: str, transfer_process_id: str):
        async with self._lock:
            key = (tenant, transfer_process_id)
            existing = self._tasks.get(key)
            if existing is not None:
                return existing, False
            task = TransferTask(tenant=tenant, transfer_process_id=transfer_process_id)
            self._tasks[key] = task
            self._by_tpid[transfer_process_id] = task
            return task, True

    async def get_by_transfer_process_id(self, transfer_process_id: str):
        async with self._lock:
            return self._by_tpid.get(transfer_process_id)


registry = TransferRegistry()

# Background pump workers. The HTTP callback only enqueues; the workers run the
# transfers. Past PUMP_MAX_CONCURRENCY tasks wait here - queued, not rejected.
_pump_queue: asyncio.Queue = asyncio.Queue()
_pump_workers: list[asyncio.Task] = []


async def _pump_worker() -> None:
    while True:
        task: TransferTask = await _pump_queue.get()
        try:
            await task.run()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - task.run must never kill a worker
            task.fail("PUMP_ERROR", _safe_error(exc))
        finally:
            _pump_queue.task_done()


@asynccontextmanager
async def _lifespan(_app):
    for _ in range(PUMP_MAX_CONCURRENCY):
        _pump_workers.append(asyncio.create_task(_pump_worker()))
    yield
    for worker in _pump_workers:
        worker.cancel()


# The generated /openapi.json and /docs are disabled: the single source of truth
# for this API is the frozen contract at src/consumer-backend-py/openapi.yaml
# (P3). Two auto-generated contracts would drift and mislead the client repo.
app = FastAPI(
    lifespan=_lifespan,
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
)

# CORS handled by the app (see CORS_ALLOWED_ORIGINS above). The middleware
# answers browser preflights itself, so an OPTIONS request never reaches a route
# and does not need X-Api-Key. Explicit origin list - no wildcard, unlike the
# connector's shared CORS, because these routes carry a secret-bearing key.
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Api-Key", "Accept", "Origin"],
    allow_credentials=False,
    max_age=600,
)


async def _require_api_key(x_api_key: Optional[str] = Header(default=None, alias="X-Api-Key")) -> None:
    if x_api_key != EDC_API_KEY:
        # Server-side only: helps diagnose 401s (a client that has not set the
        # callback authKey/authCodeId, or a vault value that diverges from
        # EDC_API_KEY). The response itself is identical for missing and wrong
        # keys and never reveals whether a transferProcessId is known.
        if x_api_key is None:
            logger.warning("Auth rejected: request without X-Api-Key")
        else:
            logger.warning("Auth rejected: wrong X-Api-Key")
        raise HTTPException(
            status_code=401,
            detail={"code": "UNAUTHORIZED", "message": "missing or invalid X-Api-Key"},
        )


def _log_phase(event: str, transfer_process_id: Optional[str] = None, **fields) -> None:
    """Emit one structured line per transfer phase, for the W0 timing harness.

    The harness reads these from `docker logs`, so the marker has to survive an
    arbitrary log prefix - hence `W0_PHASE ` followed by a single-line JSON body
    rather than structured logging config. Timestamps are wall clock, because
    they get correlated with timestamps taken outside this process.

    Contract (docs/transfer-timing-baseline.md): callback_received,
    provider_fetch_start, provider_first_byte, provider_fetch_done,
    upload_start, upload_done. Adding a phase is fine; renaming one breaks the
    harness.
    """
    record = {"w0": event, "ts": time.time(), "transferProcessId": transfer_process_id}
    record.update(fields)
    logger.info("W0_PHASE %s", json.dumps(record, separators=(",", ":"), default=str))


def get_storage_credentials():
    return {
        "endpoint": os.environ.get("STORAGE_ENDPOINT"),
        "access_key": os.environ.get("STORAGE_ACCESS_KEY"),
        "secret_key": os.environ.get("STORAGE_SECRET_KEY"),
        "is_secure": os.environ.get("STORAGE_IS_SECURE"),
    }


def _env_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "t", "yes", "y", "on"}


def get_s3_config():
    endpoint_url = os.environ.get("S3_ENDPOINT_URL")

    # Backward-compatible: accept STORAGE_ENDPOINT with or without scheme.
    if not endpoint_url:
        storage_data = get_storage_credentials()
        endpoint = (storage_data.get("endpoint") or "").strip() if storage_data else ""
        is_secure = _env_bool(storage_data.get("is_secure"), default=False)
        if endpoint:
            if endpoint.startswith("http://") or endpoint.startswith("https://"):
                endpoint_url = endpoint
            else:
                scheme = "https" if is_secure else "http"
                endpoint_url = f"{scheme}://{endpoint}"

    access_key = os.environ.get("S3_ACCESS_KEY") or os.environ.get("STORAGE_ACCESS_KEY")
    secret_key = os.environ.get("S3_SECRET_KEY") or os.environ.get("STORAGE_SECRET_KEY")

    bucket = os.environ.get("S3_BUCKET") or os.environ.get("STORAGE_BUCKET") or "downloads"
    region = os.environ.get("AWS_DEFAULT_REGION") or os.environ.get("S3_REGION") or "us-east-1"
    prefix = os.environ.get("S3_DEFAULT_PREFIX") or os.environ.get("S3_PREFIX") or "default"
    default_folder = os.environ.get("S3_DEFAULT_FOLDER") or os.environ.get("STORAGE_DEFAULT_FOLDER") or "default"

    return {
        "endpoint_url": endpoint_url,
        "access_key": access_key,
        "secret_key": secret_key,
        "bucket": bucket,
        "region": region,
        "prefix": prefix,
        "default_folder": default_folder,
    }


def _sanitize_path_segment(value: str, fallback: str = "default") -> str:
    def normalize_segment(segment: str) -> str:
        segment = segment.strip().lower()
        segment = re.sub(r"[^a-z0-9._-]", "-", segment)
        return segment.strip(".-_")

    normalized = normalize_segment(value)
    if normalized:
        return normalized

    normalized_fallback = normalize_segment(fallback)
    return normalized_fallback or "default"


def _extract_requester_hint(
    request: Request,
    transfer_process: Optional[TransferProcessStarted] = None,
) -> Optional[str]:
    requester_keys = ["requester", "requesterParticipant", "requestedBy", "participant"]

    # Priority 1: requester-like query params from incoming callback request
    for key in requester_keys:
        value = request.query_params.get(key)
        if value:
            return value

    for header in ["x-requester-participant", "x-requester", "x-participant-id"]:
        value = request.headers.get(header)
        if value:
            return value

    # Priority 2: requester from callback uri embedded in transfer payload
    # (some connector setups may not forward original query params to request)
    if transfer_process:
        for callback in transfer_process.payload.callback_addresses:
            if not callback.uri:
                continue

            callback_query = dict(parse_qsl(urlparse(callback.uri).query))
            for key in requester_keys:
                value = callback_query.get(key)
                if value:
                    return value

    # Priority 3: explicit folder override
    folder_override = request.query_params.get("folder")
    if folder_override:
        return folder_override

    return None


def _filter_proxy_query_params(request: Request) -> List[tuple[str, str]]:
    return [
        (key, value)
        for key, value in request.query_params.multi_items()
        if key.lower() not in INTERNAL_QUERY_PARAM_KEYS
    ]


def _resolve_requester_folder(
    transfer_process: TransferProcessStarted,
    s3_config: dict,
    requester_hint: Optional[str] = None,
) -> str:
    configured_default_folder = s3_config.get("default_folder") or "default"

    if requester_hint:
        return _sanitize_path_segment(requester_hint, fallback=configured_default_folder)

    return _sanitize_path_segment(configured_default_folder, fallback="default")


def _detect_content_type(headers, first_bytes: bytes) -> str:
    """Content type from the provider header, then magic detection on the head.

    Magic detection runs on the first ~8 KiB (`PEEK_BYTES`) that were peeked
    from the stream and are re-attached to it, never on the whole file - that
    is what keeps the pass-through from buffering.
    """
    content_type_header = headers.get("content-type")
    content_type = content_type_header if (content_type_header and content_type_header != "application/octet-stream") else None

    if not content_type:
        kind = filetype.guess(first_bytes)
        content_type = kind.mime if kind else None

    # Fallback to octet-stream, never to JSON. `application/octet-stream` means
    # "bytes of unknown type": an explicit octet-stream header (or a stream that
    # magic detection cannot name) is a binary payload, and labeling it
    # application/json would stamp it with a wrong .json extension (W0 finding:
    # binary 1 MiB -> .json). octet-stream maps to .bin.
    if not content_type:
        content_type = "application/octet-stream"

    return content_type


def _extension_for(content_type: str) -> str:
    ext = mimetypes.guess_extension(content_type)
    if ext:
        return ext

    if "json" in content_type:
        return ".json"
    if "csv" in content_type:
        return ".csv"
    if "pdf" in content_type:
        return ".pdf"
    if "html" in content_type:
        return ".html"
    if "xml" in content_type:
        return ".xml"
    if "text" in content_type:
        return ".txt"
    return ".bin"


def _build_object_key(
    s3_config: dict,
    asset_id: str,
    requester_folder: str,
    transfer_process_id: str,
    ext: str,
) -> str:
    participant_folder = _sanitize_path_segment(
        requester_folder,
        fallback=s3_config.get("default_folder") or "default",
    )
    timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    # Domain-segmented key (S4): {uczestnik}/transfers/{transferProcessId}/{asset}-{ts}{ext}.
    # transferProcessId scopes the object to one tenant+transfer namespace, keeps the
    # key collision-free (S1), ties it to the S2 registry identity, and leaves
    # {uczestnik}/assets/{...} free for a future asset-file upload. The presigned
    # download URL is therefore confined to exactly this key.
    filename = f"{asset_id}-{timestamp}{ext}"
    return posixpath.join(participant_folder, "transfers", transfer_process_id, filename)


def ensure_bucket_exists(client, bucket_name: str) -> None:
    try:
        client.head_bucket(Bucket=bucket_name)
        return
    except ClientError as exc:
        error_code = (exc.response.get("Error") or {}).get("Code")
        if error_code not in {"404", "NoSuchBucket", "NotFound"}:
            raise

    try:
        client.create_bucket(Bucket=bucket_name)
        print(f"Bucket '{bucket_name}' created successfully.")
    except ClientError as exc:
        error_code = (exc.response.get("Error") or {}).get("Code")
        if error_code in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
            return
        raise


def _upload_to_storage(
    s3_client,
    body: _StreamingBody,
    bucket: str,
    object_key: str,
    content_type: str,
    transfer_process_id: Optional[str] = None,
    asset_id: Optional[str] = None,
    progress=None,
) -> None:
    """Run in a worker thread: streams `body` into RustFS via managed upload.

    `upload_fileobj` with a non-seekable body uses s3transfer's
    `UploadNonSeekableInputManager`: bounded 8 MiB parts, and on any failure -
    including a provider-side error surfaced through `body.read()` - it aborts
    the in-flight multipart upload, so RustFS does not keep orphaned parts.
    `progress` (the registry's byte counter) receives per-read deltas.
    """
    _log_phase(
        "upload_start",
        transfer_process_id,
        assetId=asset_id,
        bucket=bucket,
        key=object_key,
        bytes=None,
    )
    upload_started = time.perf_counter()

    s3_client.upload_fileobj(
        body,
        bucket,
        object_key,
        ExtraArgs={"ContentType": content_type},
        Config=_TRANSFER_CONFIG,
        Callback=progress,
    )

    _log_phase(
        "upload_done",
        transfer_process_id,
        assetId=asset_id,
        bucket=bucket,
        key=object_key,
        bytes=body.total,
        elapsed_s=round(time.perf_counter() - upload_started, 4),
    )

    logger.info(f"Successfully uploaded {object_key} to S3 ({body.total} bytes)")


@app.post("/edr-endpoint/{proxy_path:path}", dependencies=[Depends(_require_api_key)])
@app.post("/edr-endpoint", dependencies=[Depends(_require_api_key)])
async def edr_endpoint(
    request: Request,
    proxy_path: str = "",
):
    """Accept a transfer callback and return immediately; the pump runs in the background.

    The response is `accepted` (the job was created and queued) or `duplicate`
    (a job for this transferProcessId already exists - EDC retries callbacks, so
    a repeated call must not start a second transfer). The connector only reads
    the status code, so the body change from `success` to `accepted` is safe.
    """
    logger.info(request)
    logger.info(proxy_path)
    logger.info("Entering edr endpoint")

    proxy_query_params = _filter_proxy_query_params(request)

    logger.info(proxy_query_params)

    # Parse the request body as JSON
    try:
        request_body = await request.json()
        transfer_process = TransferProcessStarted(**request_body)
        logger.info(request_body)
    except Exception as e:
        logger.error("Error parsing request body: %s", str(e))
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_REQUEST", "message": "request body is not a TransferProcessStarted event"},
        )

    transfer_process_id = transfer_process.payload.transfer_process_id

    _log_phase(
        "callback_received",
        transfer_process_id,
        assetId=transfer_process.payload.asset_id,
        eventType=transfer_process.type,
    )

    requester_hint = _extract_requester_hint(request, transfer_process)

    s3_config = get_s3_config()
    logger.info({k: ("***" if "key" in k else v) for k, v in s3_config.items()})

    requester_folder = _resolve_requester_folder(transfer_process, s3_config, requester_hint)

    task, created = await registry.get_or_create(requester_folder, transfer_process_id)
    if not created:
        logger.info("Duplicate callback for %s (state %s)", transfer_process_id, task.state.value)
        return JSONResponse(
            content={"status": "duplicate", "transferProcessId": transfer_process_id},
            status_code=200,
        )

    task.transfer_process = transfer_process
    task.proxy_path = proxy_path
    task.proxy_query_params = proxy_query_params
    task.requester_folder = requester_folder

    await _pump_queue.put(task)

    return JSONResponse(
        content={"status": "accepted", "transferProcessId": transfer_process_id},
        status_code=200,
    )


def _presign_get(object_key: str) -> str:
    """Presigned GET for one object, signed against the storage endpoint.

    The host in the signature comes from the same `S3_ENDPOINT_URL` the backend
    uploads through - which must therefore be the browser-reachable URL (e.g.
    http://storage.localhost via traefik, or the public storage host in a real
    deployment), not an internal container name. Signing is pure computation
    (no network I/O); the signature covers exactly `object_key`, so it cannot be
    widened to a tenant or bucket prefix.
    """
    s3_config = get_s3_config()
    endpoint = s3_config["endpoint_url"]
    if not endpoint:
        raise HTTPException(status_code=500, detail="S3 endpoint is not configured")
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=s3_config["access_key"],
        aws_secret_access_key=s3_config["secret_key"],
        region_name=s3_config["region"],
        config=Config(signature_version="s3v4"),
    )
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": s3_config["bucket"], "Key": object_key},
        ExpiresIn=DOWNLOAD_URL_TTL_SECONDS,
    )


@app.get("/transfers/{transfer_process_id}/download", dependencies=[Depends(_require_api_key)])
async def download_transferred_object(transfer_process_id: str):
    """302 to a presigned GET for the stored object.

    Bytes never pass through `consumer-backend` - it only signs and redirects,
    so the browser gets Range/resume and its own download indicator for free.
    The redirect is not cached because the signature expires.
    """
    task = await registry.get_by_transfer_process_id(transfer_process_id)
    if task is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "no job for this transferProcessId"},
        )
    if task.state != TaskState.COMPLETED or not task.object_key:
        raise HTTPException(
            status_code=409,
            detail={"code": "NOT_COMPLETED", "message": "transfer is not completed"},
        )
    url = _presign_get(task.object_key)
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})


@app.get("/transfers/{transfer_process_id}", dependencies=[Depends(_require_api_key)])
async def get_transfer_status(transfer_process_id: str):
    """State and progress of one pump job - the only source of truth for the UI.

    Polled roughly once per second; the client stops on COMPLETED or FAILED.
    Unknown id -> 404. Missing/wrong key -> 401, without revealing whether the id
    is known.
    """
    task = await registry.get_by_transfer_process_id(transfer_process_id)
    if task is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "no job for this transferProcessId"},
        )
    return task.to_status()


async def _pump_transfer(
    task: TransferTask,
    transfer_process: TransferProcessStarted,
    proxy_path: str,
    proxy_query_params: List[tuple],
    requester_folder: str,
) -> None:
    """Stream the provider payload through to storage, never buffering it whole.

    One pass over the single-shot httpx stream: the first `PEEK_BYTES` are
    collected for content-type detection and re-attached to the queue, the rest
    is pipelined into `upload_fileobj` running in a worker thread. Total time
    moves from fetch+upload to max(fetch, upload); RSS stops growing with the
    file size. Runs in a background worker (S2), with progress reported to the
    task registry.
    """
    s3_config = get_s3_config()
    if not s3_config["endpoint_url"]:
        raise HTTPException(status_code=500, detail="S3 endpoint is not configured (S3_ENDPOINT_URL or STORAGE_ENDPOINT)")
    if not s3_config["access_key"] or not s3_config["secret_key"]:
        raise HTTPException(status_code=500, detail="S3 credentials are not configured (S3_ACCESS_KEY/S3_SECRET_KEY or STORAGE_ACCESS_KEY/STORAGE_SECRET_KEY)")

    s3_client = boto3.client(
        "s3",
        endpoint_url=s3_config["endpoint_url"],
        aws_access_key_id=s3_config["access_key"],
        aws_secret_access_key=s3_config["secret_key"],
        region_name=s3_config["region"],
        config=Config(signature_version="s3v4"),
    )

    properties = transfer_process.payload.data_address.properties
    endpoint = properties.endpoint
    auth_type = properties.auth_type
    auth_code = properties.authorization

    if not endpoint or not auth_type or not auth_code:
        logger.error(f"Missing endpoint, auth_type or auth_code. endpoint={endpoint}, auth_type={auth_type}")
        raise HTTPException(status_code=400, detail="Missing or invalid endpoint, authKey or authCode parameters.")

    if proxy_path is not None and proxy_path:
        endpoint = f"{endpoint}/{proxy_path}"

    if proxy_query_params:
        endpoint = f"{endpoint}?{urlencode(proxy_query_params, doseq=True)}"

    logger.info(f"Fetching asset from provider: {endpoint}")

    transfer_process_id = transfer_process.payload.transfer_process_id
    asset_id = transfer_process.payload.asset_id
    _log_phase(
        "provider_fetch_start",
        transfer_process_id,
        assetId=asset_id,
        endpoint=endpoint,
    )

    bucket = s3_config["bucket"]
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=PUMP_QUEUE_MAXSIZE)
    body = _StreamingBody(queue, loop)

    uploader = None

    def upload_failed() -> bool:
        return uploader is not None and uploader.done() and uploader.exception() is not None

    started = time.perf_counter()
    first_byte_s = None
    total = 0
    first_bytes = b""
    content_type = None
    object_key = None
    status_code = None

    response_headers: dict = {}

    async with httpx.AsyncClient(timeout=PROVIDER_HTTP_TIMEOUT) as client:
        async with client.stream("GET", endpoint, headers={"Authorization": auth_code}) as response:
            status_code = response.status_code
            response_headers = response.headers
            try:
                async for chunk in response.aiter_bytes(chunk_size=READ_CHUNK_SIZE):
                    if first_byte_s is None:
                        first_byte_s = time.perf_counter() - started
                        _log_phase(
                            "provider_first_byte",
                            transfer_process_id,
                            elapsed_s=round(first_byte_s, 4),
                            status=status_code,
                            contentType=response.headers.get("content-type"),
                            contentLength=response.headers.get("content-length"),
                        )

                    # Peek the head for content-type detection and start the
                    # upload once we have it; the peeked bytes stay in the queue
                    # and are part of the stream the uploader reads.
                    if uploader is None:
                        first_bytes += chunk
                        if len(first_bytes) >= PEEK_BYTES:
                            content_type = _detect_content_type(response.headers, first_bytes)
                            object_key = _build_object_key(
                                s3_config, asset_id, requester_folder, transfer_process_id,
                                _extension_for(content_type),
                            )
                            task.object_key = object_key
                            task._touch()
                            await loop.run_in_executor(None, ensure_bucket_exists, s3_client, bucket)
                            logger.info(
                                f"Content-Type: {content_type}, Key: {object_key}"
                            )
                            uploader = loop.run_in_executor(
                                None,
                                _upload_to_storage,
                                s3_client, body, bucket, object_key, content_type,
                                transfer_process_id, asset_id, task.add_progress,
                            )

                    await _queue_put(queue, chunk, upload_failed)
                    total += len(chunk)

                # Truncation guard: when the provider sends Content-Length but
                # the stream ends early (a proxied upstream died and the proxy
                # closed cleanly), httpx sees a legitimate EOF - no exception.
                # Without this the truncated body would be completed as a valid
                # multipart upload instead of being aborted. Raises before EOF
                # is delivered, so the uploader wakes up on the error and
                # s3transfer aborts the in-flight multipart.
                expected = response_headers.get("content-length")
                if expected is not None:
                    try:
                        expected_bytes = int(expected)
                    except (TypeError, ValueError):
                        expected_bytes = None
                    if expected_bytes is not None and total != expected_bytes:
                        raise ConnectionError(
                            f"provider stream truncated: {total} bytes, "
                            f"Content-Length says {expected_bytes}"
                        )
            except Exception as exc:
                body.error = uploader.exception() if upload_failed() else exc
                raise
            finally:
                try:
                    await _queue_put(queue, _EOF, upload_failed)
                except _UploadAborted:
                    pass

    # File smaller than the peek window: the whole stream is already in the
    # queue, so detection and the upload start after the read finished.
    if uploader is None:
        content_type = _detect_content_type(response_headers, first_bytes)
        object_key = _build_object_key(
            s3_config, asset_id, requester_folder, transfer_process_id,
            _extension_for(content_type),
        )
        task.object_key = object_key
        task._touch()
        await loop.run_in_executor(None, ensure_bucket_exists, s3_client, bucket)
        logger.info(f"Content-Type: {content_type}, Key: {object_key}")
        uploader = loop.run_in_executor(
            None,
            _upload_to_storage,
            s3_client, body, bucket, object_key, content_type,
            transfer_process_id, asset_id, task.add_progress,
        )

    content_length = response_headers.get("content-length")
    if content_length is not None:
        try:
            task.total_bytes = int(content_length)
        except (TypeError, ValueError):
            task.total_bytes = None

    _log_phase(
        "provider_fetch_done",
        transfer_process_id,
        elapsed_s=round(time.perf_counter() - started, 4),
        ttfb_s=round(first_byte_s, 4) if first_byte_s is not None else None,
        status=status_code,
        bytes=total,
    )

    if upload_failed():
        body.error = uploader.exception()
        raise body.error

    await uploader


if __name__ == "__main__":
    if not os.path.exists("data"):
        os.makedirs("data")
    uvicorn.run("app:app", host=IP, port=PORT, reload=False)