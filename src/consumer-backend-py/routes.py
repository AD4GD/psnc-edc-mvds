"""HTTP surface: the transfer callback, the status endpoint and the download redirect.

The only layer that knows about `Request`, status codes and `HTTPException`.
Everything below it (pump, storage, naming) is framework-free.
"""
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from urllib.parse import parse_qsl, urlparse

from errors import ConfigurationError
from models import TransferProcessStarted
from naming import resolve_requester_folder
from registry import TaskState, registry
from s3 import get_s3_config, presign_get
from security import require_api_key
from telemetry import log_phase
from worker import pump_queue

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_api_key)])

INTERNAL_QUERY_PARAM_KEYS = {
    "requester",
    "requesterparticipant",
    "requestedby",
    "participant",
    "folder",
}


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


def _filter_proxy_query_params(request: Request) -> List[tuple]:
    return [
        (key, value)
        for key, value in request.query_params.multi_items()
        if key.lower() not in INTERNAL_QUERY_PARAM_KEYS
    ]


@router.post("/edr-endpoint/{proxy_path:path}")
@router.post("/edr-endpoint")
async def edr_endpoint(request: Request, proxy_path: str = ""):
    """Accept a transfer callback and return immediately; the pump runs in the background.

    The response is `accepted` (the job was created and queued) or `duplicate`
    (a job for this transferProcessId already exists - EDC retries callbacks, so
    a repeated call must not start a second transfer). The connector only reads
    the status code, so the body change from `success` to `accepted` is safe.
    """
    proxy_query_params = _filter_proxy_query_params(request)

    try:
        request_body = await request.json()
        transfer_process = TransferProcessStarted(**request_body)
    except Exception as exc:  # noqa: BLE001 - any parse failure is the same 422
        logger.error("Error parsing request body: %s", str(exc))
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_REQUEST", "message": "request body is not a TransferProcessStarted event"},
        )

    transfer_process_id = transfer_process.payload.transfer_process_id

    log_phase(
        "callback_received",
        transfer_process_id,
        assetId=transfer_process.payload.asset_id,
        eventType=transfer_process.type,
    )

    requester_hint = _extract_requester_hint(request, transfer_process)
    s3_config = get_s3_config()
    requester_folder = resolve_requester_folder(s3_config, requester_hint)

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

    await pump_queue.put(task)

    return JSONResponse(
        content={"status": "accepted", "transferProcessId": transfer_process_id},
        status_code=200,
    )


@router.get("/transfers/{transfer_process_id}/download")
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
    try:
        url = presign_get(task.object_key)
    except ConfigurationError as exc:
        # A deployment problem, not a client one: the pump could only have
        # stored this object with a working endpoint, so reaching here means the
        # configuration changed under a running process.
        logger.error("Cannot sign a download URL: %s", exc)
        raise HTTPException(status_code=500, detail="S3 endpoint is not configured")
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})


@router.get("/transfers/{transfer_process_id}")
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
