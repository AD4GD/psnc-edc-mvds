"""The async-to-sync bridge that lets a provider stream feed `upload_fileobj`."""
import asyncio
import logging
import time
from typing import Optional

from boto3.s3.transfer import TransferConfig

from config import MULTIPART_CHUNK_SIZE, MULTIPART_THRESHOLD
from errors import UploadAborted
from telemetry import log_phase

logger = logging.getLogger(__name__)

TRANSFER_CONFIG = TransferConfig(
    multipart_threshold=MULTIPART_THRESHOLD,
    multipart_chunksize=MULTIPART_CHUNK_SIZE,
    max_concurrency=4,
)

EOF_SENTINEL = object()


class StreamingBody:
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
        if item is EOF_SENTINEL:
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


async def queue_put(queue: asyncio.Queue, item, abort_check) -> None:
    """Put one item, pausing the reader when the queue is full (backpressure).

    `abort_check()` returning True means the upload already failed, so nobody
    will drain the queue - stop instead of waiting for a consumer that is gone.
    """
    while True:
        if abort_check():
            raise UploadAborted()
        try:
            queue.put_nowait(item)
            return
        except asyncio.QueueFull:
            await asyncio.sleep(0.001)


def upload_to_storage(
    s3_client,
    body: StreamingBody,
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
    log_phase(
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
        Config=TRANSFER_CONFIG,
        Callback=progress,
    )

    log_phase(
        "upload_done",
        transfer_process_id,
        assetId=asset_id,
        bucket=bucket,
        key=object_key,
        bytes=body.total,
        elapsed_s=round(time.perf_counter() - upload_started, 4),
    )

    logger.info("Successfully uploaded %s to S3 (%d bytes)", object_key, body.total)
