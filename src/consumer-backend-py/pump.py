"""The transfer pump: fetch from the provider, stream into storage, retry.

Runs in a background worker, so failures are domain exceptions rather than
`HTTPException` - a status code raised here would never reach a client.
"""
import asyncio
import hashlib
import json
import logging
import random
import time
from dataclasses import dataclass
from typing import List, Optional
from urllib.parse import urlencode

import httpx

from config import (
    PEEK_BYTES,
    PROVIDER_HTTP_TIMEOUT,
    PUMP_QUEUE_MAXSIZE,
    PUMP_RETRY_BACKOFF_BASE_S,
    PUMP_RETRY_BACKOFF_MAX_S,
    PUMP_RETRY_MAX_ATTEMPTS,
    PUMP_UPLOAD_ABORT_WAIT_S,
    PUMP_VERIFY_AFTER_UPLOAD,
    READ_CHUNK_SIZE,
)
from errors import ConfigurationError, TruncationDetected, UploadAborted, safe_error
from models import TransferProcessStarted
from naming import build_object_key, resolve_file_type, sanitize_path_segment
from registry import TaskState, TransferTask
from s3 import (
    delete_object_best_effort,
    ensure_bucket_exists,
    get_s3_config,
    make_s3_client,
    require_complete_config,
)
from streaming import EOF_SENTINEL, StreamingBody, queue_put, upload_to_storage
from telemetry import log_phase

logger = logging.getLogger(__name__)


@dataclass
class PumpResult:
    object_key: str
    content_type: str
    bytes: int
    sha256: str


def build_provider_url(
    transfer_process: TransferProcessStarted,
    proxy_path: str,
    proxy_query_params: List[tuple],
) -> tuple:
    """Provider EDR URL: base endpoint plus proxied path and query."""
    properties = transfer_process.payload.data_address.properties
    endpoint = properties.endpoint
    auth_type = properties.auth_type
    auth_code = properties.authorization

    if not endpoint or not auth_type or not auth_code:
        logger.error("Missing endpoint, auth_type or auth_code. endpoint=%s, auth_type=%s", endpoint, auth_type)
        raise ConfigurationError("Missing or invalid endpoint, authKey or authCode parameters.")

    if proxy_path is not None and proxy_path:
        endpoint = f"{endpoint}/{proxy_path}"

    if proxy_query_params:
        endpoint = f"{endpoint}?{urlencode(proxy_query_params, doseq=True)}"

    return endpoint, auth_code


def is_retryable(exc: BaseException) -> bool:
    """Whether a pump failure is worth another attempt.

    Transport errors, timeouts, truncation and upload failures are retried. A 4xx
    from the provider is not: a bad token or a missing asset repeats every time.
    """
    if isinstance(exc, asyncio.CancelledError):
        return False
    if isinstance(exc, ConfigurationError):
        return False
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code >= 500 or exc.response.status_code == 429
    return True


def retry_delay(attempt: int) -> float:
    """Exponential backoff for the 1-based `attempt` that just failed.

    The jitter keeps concurrent pumps from reconnecting in lockstep.
    """
    delay = min(PUMP_RETRY_BACKOFF_MAX_S, PUMP_RETRY_BACKOFF_BASE_S * (2 ** (attempt - 1)))
    return delay * random.uniform(0.75, 1.25)


async def await_uploader_shutdown(uploader, transfer_process_id: str) -> None:
    """Wait for a failed attempt's upload thread to finish aborting its multipart.

    The abort runs in that thread, so a fetch-side exception reaches the pump
    first; without waiting, the next attempt starts while the previous one is
    still aborting parts and still firing progress callbacks.
    """
    if uploader is None or uploader.done():
        return
    try:
        await asyncio.wait_for(asyncio.shield(uploader), timeout=PUMP_UPLOAD_ABORT_WAIT_S)
    except asyncio.TimeoutError:
        logger.warning(
            "Transfer %s: upload thread did not finish aborting within %.0fs; "
            "a multipart may linger until storage expires it",
            transfer_process_id, PUMP_UPLOAD_ABORT_WAIT_S,
        )
    except Exception as exc:  # noqa: BLE001 - this is the abort's own error, not the cause
        logger.debug("Transfer %s: upload thread ended with %s", transfer_process_id, safe_error(exc))


async def pump_transfer_once(
    task: TransferTask,
    endpoint: str,
    auth_code: str,
    s3_client,
    s3_config: dict,
    requester_folder: str,
    transfer_process_id: str,
    asset_id: str,
    name: Optional[str] = None,
) -> PumpResult:
    """One fetch+upload pass over the single-shot stream, never buffering the payload.

    The peeked head feeds content-type detection and is re-attached to the queue;
    the rest is pipelined into the upload thread. Hashed while streaming, so the
    caller can compare against the verification re-fetch.
    """
    # A fresh attempt starts a fresh byte counter: the status endpoint shows
    # progress for the attempt in flight, not a counter that keeps climbing
    # across retries.
    task.bytes_transferred = 0
    task.total_bytes = None

    log_phase(
        "provider_fetch_start",
        transfer_process_id,
        assetId=asset_id,
        endpoint=endpoint,
    )

    bucket = s3_config["bucket"]
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=PUMP_QUEUE_MAXSIZE)
    body = StreamingBody(queue, loop)

    uploader = None

    def upload_failed() -> bool:
        return uploader is not None and uploader.done() and uploader.exception() is not None

    started = time.perf_counter()
    first_byte_s = None
    total = 0
    digest = hashlib.sha256()
    first_bytes = b""
    content_type = None
    object_key = None
    status_code = None

    response_headers: dict = {}

    try:
        async with httpx.AsyncClient(timeout=PROVIDER_HTTP_TIMEOUT) as client:
            async with client.stream("GET", endpoint, headers={"Authorization": auth_code}) as response:
                status_code = response.status_code
                response_headers = response.headers
                if status_code != 200:
                    # Without this the error body would be uploaded as if it were the
                    # payload and the task would report COMPLETED.
                    raise httpx.HTTPStatusError(
                        f"provider fetch failed with {status_code}",
                        request=response.request,
                        response=response,
                    )
                try:
                    async for chunk in response.aiter_bytes(chunk_size=READ_CHUNK_SIZE):
                        digest.update(chunk)
                        if first_byte_s is None:
                            first_byte_s = time.perf_counter() - started
                            log_phase(
                                "provider_first_byte",
                                transfer_process_id,
                                elapsed_s=round(first_byte_s, 4),
                                status=status_code,
                                contentType=response.headers.get("content-type"),
                                contentLength=response.headers.get("content-length"),
                            )

                        # Peeked bytes stay in the queue and remain part of the
                        # stream the uploader reads.
                        if uploader is None:
                            first_bytes += chunk
                            if len(first_bytes) >= PEEK_BYTES:
                                content_type, extension = resolve_file_type(
                                    task.declared_content_type, response.headers.get("content-type"),
                                    first_bytes, endpoint, complete=False,
                                )
                                object_key = build_object_key(
                                    s3_config, asset_id, requester_folder, transfer_process_id, extension, name,
                                )
                                task.object_key = object_key
                                task.touch()
                                await loop.run_in_executor(None, ensure_bucket_exists, s3_client, bucket)
                                logger.info("Content-Type: %s, Key: %s", content_type, object_key)
                                uploader = loop.run_in_executor(
                                    None,
                                    upload_to_storage,
                                    s3_client, body, bucket, object_key, content_type,
                                    transfer_process_id, asset_id, task.add_progress,
                                )

                        await queue_put(queue, chunk, upload_failed)
                        total += len(chunk)

                    # A stream that ends early looks like a legitimate EOF to httpx.
                    # Raising before EOF reaches the uploader is what makes s3transfer
                    # abort instead of completing a truncated object.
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
                        await queue_put(queue, EOF_SENTINEL, upload_failed)
                    except UploadAborted:
                        pass

        # File smaller than the peek window: the whole stream is already queued,
        # so detection and the upload start only after the read finished.
        if uploader is None:
            content_type, extension = resolve_file_type(
                task.declared_content_type, response_headers.get("content-type"),
                first_bytes, endpoint, complete=True,
            )
            object_key = build_object_key(
                s3_config, asset_id, requester_folder, transfer_process_id, extension, name,
            )
            task.object_key = object_key
            task.touch()
            await loop.run_in_executor(None, ensure_bucket_exists, s3_client, bucket)
            logger.info("Content-Type: %s, Key: %s", content_type, object_key)
            uploader = loop.run_in_executor(
                None,
                upload_to_storage,
                s3_client, body, bucket, object_key, content_type,
                transfer_process_id, asset_id, task.add_progress,
            )

        content_length = response_headers.get("content-length")
        if content_length is not None:
            try:
                task.total_bytes = int(content_length)
            except (TypeError, ValueError):
                task.total_bytes = None

        log_phase(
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
    except BaseException:
        # The uploader thread is still alive on every failure path, and its abort
        # only runs once EOF_SENTINEL wakes it. Returning without waiting would
        # overlap the next attempt with the previous one's abort and progress calls.
        await await_uploader_shutdown(uploader, transfer_process_id)
        raise

    # The re-fetch below compares two provider reads and says nothing about what
    # storage kept, so check the stored length too - one HEAD, and it catches a
    # completed multipart that lost parts.
    stored = await loop.run_in_executor(
        None, lambda: s3_client.head_object(Bucket=bucket, Key=object_key)
    )
    stored_bytes = stored.get("ContentLength")
    if stored_bytes is not None and stored_bytes != total:
        raise TruncationDetected(
            f"stored object is {stored_bytes}B but {total}B were streamed into it"
        )

    return PumpResult(
        object_key=object_key,
        content_type=content_type,
        bytes=total,
        sha256=digest.hexdigest(),
    )


async def verify_payload(
    endpoint: str,
    auth_code: str,
    transfer_process_id: str,
    asset_id: str,
):
    """Re-fetch the payload and hash it, to catch a silent truncation.

    Returns `(bytes, sha256)`, or None when the provider refuses the second read
    with 401/403 - a single-use or expired EDR token is not a truncation signal,
    so the upload is then accepted unverified.
    """
    started = time.perf_counter()
    log_phase(
        "provider_verify_start",
        transfer_process_id,
        assetId=asset_id,
        endpoint=endpoint,
    )
    digest = hashlib.sha256()
    total = 0
    status_code = None
    async with httpx.AsyncClient(timeout=PROVIDER_HTTP_TIMEOUT) as client:
        async with client.stream("GET", endpoint, headers={"Authorization": auth_code}) as response:
            status_code = response.status_code
            if status_code in (401, 403):
                log_phase(
                    "provider_verify_done",
                    transfer_process_id,
                    elapsed_s=round(time.perf_counter() - started, 4),
                    status=status_code,
                    skipped=True,
                )
                logger.warning(
                    "Verification re-fetch refused with %s (single-use or expired EDR token?); "
                    "accepting the uploaded object without comparison",
                    status_code,
                )
                return None
            if status_code != 200:
                raise httpx.HTTPStatusError(
                    f"provider re-fetch failed with {status_code}",
                    request=response.request,
                    response=response,
                )
            async for chunk in response.aiter_bytes(chunk_size=READ_CHUNK_SIZE):
                digest.update(chunk)
                total += len(chunk)

    log_phase(
        "provider_verify_done",
        transfer_process_id,
        elapsed_s=round(time.perf_counter() - started, 4),
        status=status_code,
        bytes=total,
        sha256=digest.hexdigest(),
    )
    return total, digest.hexdigest()


async def pump_transfer(
    task: TransferTask,
    transfer_process: TransferProcessStarted,
    proxy_path: str,
    proxy_query_params: List[tuple],
    requester_folder: str,
    name: Optional[str] = None,
) -> PumpResult:
    """Stream the provider payload through to storage, retrying on breakage.

    Every attempt restarts from byte zero: the connector's public API does not
    forward `Range` to the source and always answers 200 from the first byte, so
    do not add a Range header here. The previous attempt's upload is aborted, or
    its truncated object deleted, before the next one starts.
    """
    endpoint, auth_code = build_provider_url(transfer_process, proxy_path, proxy_query_params)
    logger.info("Fetching asset from provider: %s", endpoint)

    transfer_process_id = transfer_process.payload.transfer_process_id
    asset_id = transfer_process.payload.asset_id

    s3_config = get_s3_config()
    require_complete_config(s3_config)
    s3_client = make_s3_client(s3_config)

    last_exc: Optional[BaseException] = None
    for attempt in range(1, PUMP_RETRY_MAX_ATTEMPTS + 1):
        try:
            result = await pump_transfer_once(
                task, endpoint, auth_code, s3_client, s3_config,
                requester_folder, transfer_process_id, asset_id, name,
            )
            if PUMP_VERIFY_AFTER_UPLOAD:
                verified = await verify_payload(endpoint, auth_code, transfer_process_id, asset_id)
                if verified is None:
                    task.verification = "SKIPPED"
                elif verified[0] != result.bytes or verified[1] != result.sha256:
                    raise TruncationDetected(
                        f"payload differs between fetch passes: upload {result.bytes}B "
                        f"sha256 {result.sha256[:12]}…, verify {verified[0]}B sha256 {verified[1][:12]}…"
                    )
                else:
                    task.verification = "VERIFIED"
            else:
                task.verification = "DISABLED"
            logger.info("Transfer %s completed after %d attempt(s)", transfer_process_id, attempt)
            return result
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - retry/backoff is per-attempt here
            last_exc = exc
            if not is_retryable(exc) or attempt >= PUMP_RETRY_MAX_ATTEMPTS:
                break
            delete_object_best_effort(s3_client, s3_config["bucket"], task.object_key)
            delay = retry_delay(attempt)
            logger.warning(
                "Transfer %s attempt %d/%d failed (%s); retrying in %.1fs",
                transfer_process_id, attempt, PUMP_RETRY_MAX_ATTEMPTS,
                safe_error(exc), delay,
            )
            await asyncio.sleep(delay)

    delete_object_best_effort(s3_client, s3_config["bucket"], task.object_key)
    if last_exc is None:
        raise RuntimeError("pump ended without a result and without an error")
    raise last_exc


def distribution_names(ids: List[str]) -> List[str]:
    """Object names for distribution ids: safe characters, unique within the bundle."""
    names: List[str] = []
    for distribution_id in ids:
        base = f"distributions/{sanitize_path_segment(distribution_id, fallback='distribution')}"
        name, n = base, 2
        while name in names:
            name, n = f"{base}-{n}", n + 1
        names.append(name)
    return names


async def pump_bundle(task: TransferTask) -> None:
    """Fetch every distribution of one transfer through its EDR, each into its own object, then write manifest.json.

    A distribution that fails is recorded in the manifest and the rest still run; the job fails only when none
    was stored. Each source is read with a single request: a paginated API gives its first page only.
    """
    transfer_process_id = task.transfer_process.payload.transfer_process_id
    asset_id = task.transfer_process.payload.asset_id
    files = []
    for distribution, name in zip(task.distributions, distribution_names([d["id"] for d in task.distributions])):
        entry = {"id": distribution["id"], "title": distribution.get("title"), "mediaType": distribution.get("mediaType"),
                 "status": "COMPLETED", "objectKey": None, "contentType": None, "bytes": None, "error": None}
        task.declared_content_type = distribution.get("mediaType")
        task.object_key = None
        try:
            result = await pump_transfer(
                task, task.transfer_process, f"distributions/{distribution['id']}", task.proxy_query_params,
                task.requester_folder, name,
            )
            entry.update(objectKey=result.object_key, contentType=result.content_type, bytes=result.bytes)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - one source failing must not stop the others
            logger.warning("Transfer %s: distribution %s failed: %s", transfer_process_id, distribution["id"], safe_error(exc))
            entry.update(status="FAILED", error=safe_error(exc))
        files.append(entry)
        task.files = files
        task.touch()

    s3_config = get_s3_config()
    manifest_key = build_object_key(s3_config, asset_id, task.requester_folder, transfer_process_id, ".json", "manifest")
    manifest = {"transferProcessId": transfer_process_id, "assetId": asset_id, "files": files}
    s3_client = make_s3_client(s3_config)
    await asyncio.get_running_loop().run_in_executor(None, lambda: s3_client.put_object(
        Bucket=s3_config["bucket"], Key=manifest_key, ContentType="application/json",
        Body=json.dumps(manifest, indent=2, ensure_ascii=False).encode()))
    task.manifest_key = manifest_key
    task.object_key = None
    if all(entry["status"] == "FAILED" for entry in files):
        raise RuntimeError(f"none of the {len(files)} distributions was stored; see {manifest_key}")


async def run_task(task: TransferTask) -> None:
    """Drive one registry task through the pump, recording its outcome."""
    task.state = TaskState.RUNNING
    task.touch()
    try:
        if task.distributions:
            await pump_bundle(task)
        else:
            await pump_transfer(
                task,
                task.transfer_process,
                task.proxy_path,
                task.proxy_query_params,
                task.requester_folder,
            )
        task.state = TaskState.COMPLETED
        task.touch()
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001 - a pump failure is a FAILED job
        task.fail("PUMP_ERROR", safe_error(exc))
