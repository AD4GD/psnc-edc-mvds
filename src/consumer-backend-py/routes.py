"""The only layer that knows about `Request`, status codes and `HTTPException`."""
import json
import logging
import re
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
    "assetcontenttype",
    "distributions",
}

# the provider's distribution ids (src/edc-connector/extensions/dcat-distributions/README.md)
DISTRIBUTION_ID = re.compile(r"^[A-Za-z0-9._~:-]{1,128}$")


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

    # Priority 2: callback uri in the payload - some connector setups do not
    # forward the original query params on the request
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


def _extract_asset_content_type(
    request: Request,
    transfer_process: TransferProcessStarted,
) -> Optional[str]:
    """Content type the asset declares; the dashboard adds it to the callback URI."""
    value = request.query_params.get("assetContentType")
    if value:
        return value

    for callback in transfer_process.payload.callback_addresses:
        value = dict(parse_qsl(urlparse(callback.uri).query)).get("assetContentType")
        if value:
            return value

    return None


def _extract_distributions(request: Request, transfer_process: TransferProcessStarted) -> list:
    """The bundle the dashboard asks for: a JSON list of {"id", "title", "mediaType"} in `distributions`."""
    raw = request.query_params.get("distributions")
    for callback in transfer_process.payload.callback_addresses:
        raw = raw or dict(parse_qsl(urlparse(callback.uri).query)).get("distributions")
    if not raw:
        return []
    try:
        distributions = json.loads(raw)
    except ValueError:
        distributions = None
    valid = isinstance(distributions, list) and all(
        isinstance(d, dict) and isinstance(d.get("id"), str) and DISTRIBUTION_ID.match(d["id"]) for d in distributions
    )
    if not valid or len({d["id"] for d in distributions}) != len(distributions):
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_DISTRIBUTIONS",
                    "message": 'distributions must be a JSON list of {"id", "title", "mediaType"} with distinct valid ids'},
        )
    return [{"id": d["id"], "title": d.get("title"), "mediaType": d.get("mediaType")} for d in distributions]


def _filter_proxy_query_params(request: Request) -> List[tuple]:
    return [
        (key, value)
        for key, value in request.query_params.multi_items()
        if key.lower() not in INTERNAL_QUERY_PARAM_KEYS
    ]


@router.post("/edr-endpoint/{proxy_path:path}")
@router.post("/edr-endpoint")
async def edr_endpoint(request: Request, proxy_path: str = ""):
    """Queue a transfer and answer at once; the pump runs in the background.

    EDC retries callbacks, so a repeat answers `duplicate` rather than starting a
    second transfer.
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
    distributions = _extract_distributions(request, transfer_process)
    if distributions and proxy_path:
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_REQUEST", "message": "a bundle of distributions takes no proxy path"},
        )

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
    task.declared_content_type = _extract_asset_content_type(request, transfer_process)
    task.distributions = distributions

    await pump_queue.put(task)

    return JSONResponse(
        content={"status": "accepted", "transferProcessId": transfer_process_id},
        status_code=200,
    )


@router.get("/transfers/{transfer_process_id}/download")
async def download_transferred_object(transfer_process_id: str):
    """302 to a presigned GET; bytes never pass through this service.

    Redirecting gives the browser range requests and its own download indicator.
    Not cached, because the signature expires. A bundle answers 200 with a presigned
    GET for its manifest and for every stored file instead.
    """
    task = await registry.get_by_transfer_process_id(transfer_process_id)
    if task is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "no job for this transferProcessId"},
        )
    if task.distributions and task.state == TaskState.COMPLETED:
        try:
            files = [{**entry, "url": presign_get(entry["objectKey"]) if entry["objectKey"] else None} for entry in task.files]
            manifest = presign_get(task.manifest_key)
        except ConfigurationError as exc:
            logger.error("Cannot sign a download URL: %s", exc)
            raise HTTPException(status_code=500, detail="S3 endpoint is not configured")
        return JSONResponse({"manifest": manifest, "files": files}, headers={"Cache-Control": "no-store"})
    if task.state != TaskState.COMPLETED or not task.object_key:
        raise HTTPException(
            status_code=409,
            detail={"code": "NOT_COMPLETED", "message": "transfer is not completed"},
        )
    try:
        url = presign_get(task.object_key)
    except ConfigurationError as exc:
        # The pump could only have stored this object with a working endpoint, so
        # reaching here means the configuration changed under a running process.
        logger.error("Cannot sign a download URL: %s", exc)
        raise HTTPException(status_code=500, detail="S3 endpoint is not configured")
    return RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store"})


@router.get("/transfers/{transfer_process_id}")
async def get_transfer_status(transfer_process_id: str):
    """State and progress of one pump job; polled until COMPLETED or FAILED."""
    task = await registry.get_by_transfer_process_id(transfer_process_id)
    if task is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "NOT_FOUND", "message": "no job for this transferProcessId"},
        )
    return task.to_status()
