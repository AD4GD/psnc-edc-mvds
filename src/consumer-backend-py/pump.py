"""The transfer pump: fetch from the provider, stream into storage, retry.

Framework-free. Everything here runs inside a background worker long after the
HTTP callback was answered, so failures are domain exceptions (`errors.py`), not
`HTTPException` - a status code raised here would never reach a client and would
only be stringified into the task's `error.message`.
"""
import asyncio
import hashlib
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
from naming import build_object_key, detect_content_type, extension_for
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
    """Provider EDR URL for one pump: base endpoint + proxied path/query.

    The same URL is used by every fetch attempt and by the S6 verification
    re-fetch, so it is built once and passed down rather than recomputed per
    attempt.
    """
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

    The whole point of S6 is to survive a broken provider leg, so transport
    errors, timeouts, silent truncation and upload failures are retryable. Not
    retried: a cancelled worker (shutdown), our own configuration errors, and
    definitive 4xx from the provider (a bad token or a missing asset repeats on
    every attempt, retrying just burns the budget). 429 (rate limit) is
    retryable.
    """
    if isinstance(exc, asyncio.CancelledError):
        return False
    if isinstance(exc, ConfigurationError):
        return False
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code >= 500 or exc.response.status_code == 429
    return True


def retry_delay(attempt: int) -> float:
    """Exponential backoff with jitter, capped.

    `attempt` is the attempt that just failed (1-based), so the first retry
    waits ~`base`, the second ~`2*base`, and so on, capped at `max`. The ±25%
    jitter keeps concurrent pumps (multi-tenant: several participants retrying
    at once) from reconnecting in lockstep.
    """
    delay = min(PUMP_RETRY_BACKOFF_MAX_S, PUMP_RETRY_BACKOFF_BASE_S * (2 ** (attempt - 1)))
    return delay * random.uniform(0.75, 1.25)


async def await_uploader_shutdown(uploader, transfer_process_id: str) -> None:
    """Wait for a failed attempt's upload thread to finish aborting its multipart.

    `upload_fileobj` runs in a worker thread and aborts the multipart from
    there, so an exception raised on the fetch side reaches the pump *before*
    the abort has run. Waiting here makes "the previous attempt left no
    multipart behind" true at the moment the next attempt starts, and stops the
    dying uploader's progress callbacks from landing on the retried attempt's
    freshly reset byte counter.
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
) -> PumpResult:
    """One full fetch+upload pass, streaming, never buffering the payload.

    One pass over the single-shot httpx stream: the first `PEEK_BYTES` are
    collected for content-type detection and re-attached to the queue, the rest
    is pipelined into `upload_fileobj` running in a worker thread. Total time
    moves from fetch+upload to max(fetch, upload); RSS stops growing with the
    file size. The payload is hashed while it streams, so the caller can compare
    it against the verification re-fetch (S6).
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
                    # A non-200 (bad/expired token 401/403, provider 5xx) must not
                    # be streamed as if it were the payload: the error body is small,
                    # so without this guard it would be uploaded as a "successful"
                    # transfer and the task would report COMPLETED. Raising here lets
                    # the retry wrapper decide - a 4xx is non-retryable (the token is
                    # broken, not the connection), a 5xx is retried with backoff.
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

                        # Peek the head for content-type detection and start the
                        # upload once we have it; the peeked bytes stay in the queue
                        # and are part of the stream the uploader reads.
                        if uploader is None:
                            first_bytes += chunk
                            if len(first_bytes) >= PEEK_BYTES:
                                content_type = detect_content_type(response.headers, first_bytes)
                                object_key = build_object_key(
                                    s3_config, asset_id, requester_folder, transfer_process_id,
                                    extension_for(content_type),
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

                    # Truncation guard: when the provider sends Content-Length but
                    # the stream ends early (a proxied upstream died and the proxy
                    # closed cleanly), httpx sees a legitimate EOF - no exception.
                    # Without this the truncated body would be completed as a valid
                    # multipart upload instead of being aborted. Raises before EOF
                    # is delivered, so the uploader wakes up on the error and
                    # s3transfer aborts the in-flight multipart. Applies only when
                    # the provider does send Content-Length; this stack's public API
                    # does not (contentLength: null), which is what the S6
                    # verification re-fetch is for.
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

        # File smaller than the peek window: the whole stream is already in the
        # queue, so detection and the upload start after the read finished.
        if uploader is None:
            content_type = detect_content_type(response_headers, first_bytes)
            object_key = build_object_key(
                s3_config, asset_id, requester_folder, transfer_process_id,
                extension_for(content_type),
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
        # Every failure path leaves the uploader thread alive: s3transfer only
        # learns about the break when `body.read()` raises, and the abort of the
        # in-flight multipart happens inside that thread, after the `EOF_SENTINEL`
        # above wakes it. Returning here without waiting would let the next attempt
        # start - resetting the progress counter - while the previous one is
        # still aborting parts and still firing `task.add_progress`. S6's AC
        # wants that multipart gone before the retry, not merely scheduled.
        await await_uploader_shutdown(uploader, transfer_process_id)
        raise

    # Storage-side check, the cheap half of "the object is not truncated": the
    # re-fetch below compares the two *provider* reads, which says nothing about
    # what RustFS actually stored. A completed multipart whose object is shorter
    # than the bytes we streamed means the storage side lost parts - free to
    # detect (one HEAD), and worth detecting on an alpha-version store (S0/S5).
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
    """Re-fetch the payload from the provider and hash it (S6).

    The public API sends no Content-Length and W4a (a size probe) is deferred,
    so the only way the backend can tell a complete file from a silently
    truncated one is to read it again and compare. Returns `(bytes, sha256)`, or
    None when the provider refuses the second read with 401/403 - a token-level
    refusal after the upload pass already succeeded (e.g. a single-use or
    expired EDR token) is not a truncation signal, and truncation never
    manifests as 401 (the connector's public API answers 200 until the stream
    ends), so in that edge case the upload is accepted without verification.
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
) -> None:
    """Stream the provider payload through to storage, retrying on breakage (S6).

    The provider leg is the retryable part and it always restarts from byte
    zero: the connector's public API neither forwards `Range` to the source nor
    propagates a partial status - the response is always 200 from the first
    byte (established by the L3a experiment). Do NOT "fix" this by adding a
    Range header here. Each attempt is therefore a fresh fetch plus a fresh
    multipart upload (restart-from-scratch, not resume): S1 deliberately
    streams through a non-seekable `StreamingBody`, so there is nothing to
    resume from, and the restart is what keeps a broken attempt from leaving an
    orphaned multipart behind (the previous attempt's upload is aborted, or its
    completed-but-truncated object deleted, before the next attempt starts).

    After a "clean" upload the payload is re-fetched once and compared by byte
    count + sha256 (PUMP_VERIFY_AFTER_UPLOAD) to catch a silent truncation -
    a source killed mid-stream or a connector restart ends with a clean EOF and
    no exception, and without Content-Length the truncated object would
    otherwise be accepted as complete. A mismatch fails the attempt and the
    whole pump is retried with backoff.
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
                requester_folder, transfer_process_id, asset_id,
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
            return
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


async def run_task(task: TransferTask) -> None:
    """Drive one registry task through the pump, recording its outcome.

    Lives here rather than on `TransferTask` so the registry stays a pure data
    structure and the dependency runs one way (pump -> registry).
    """
    task.state = TaskState.RUNNING
    task.touch()
    try:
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
