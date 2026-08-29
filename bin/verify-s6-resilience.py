#!/usr/bin/env python3
"""S6 (DEM-704) - verify resilience to provider-side breaks.

Drives `consumer-backend`'s pump directly (POST /edr-endpoint with a crafted
TransferProcessStarted callback), pointed at `w0-bytes-source` running in its
S6 break modes, and checks the retry, backoff, silent-truncation detection,
cleanup and failure-exhaustion behaviour.

The connector is deliberately not in the loop: what S6 adds lives entirely in
`consumer-backend`, and a direct callback keeps the source of failure precise
(a real connector path is covered by `transfer-timing --lanes storage`, which
verifies sha256 end-to-end). The callback shape is the one the connector sends
on a real transfer, so the code under test is the same.

Requires the stack with the w0 overlay up and `w0-bytes-source` reachable from
`consumer-backend` by container name:

  bin/devstack -f w0.yaml up -d w0-source storage consumer-backend
  venv/bin/python bin/verify-s6-resilience.py

Environment overrides (all optional): W0_CONSUMER_BACKEND (default
http://consumer.backend.localhost), W0_API_KEY (default password),
W0_SOURCE_INTERNAL (default http://w0-source:8000), W0_S3_ENDPOINT / keys /
bucket / folder as in transfer-timing.py, W0_SOURCE_CONTAINER (default
edc_connector_devstack-w0-source-1, restarted between scenarios to reset the
source's failfirst counter).

Exit code: 0 when every scenario passes, 1 otherwise.
"""

import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from urllib.parse import urlparse

import boto3
import requests
from botocore.client import Config

BACKEND = os.environ.get("W0_CONSUMER_BACKEND", "http://consumer.backend.localhost")
API_KEY = os.environ.get("W0_API_KEY", "password")
SOURCE = os.environ.get("W0_SOURCE_INTERNAL", "http://w0-source:8000")
SOURCE_HOST = os.environ.get("W0_SOURCE_HOST", "http://127.0.0.1:8790")
SOURCE_CONTAINER = os.environ.get("W0_SOURCE_CONTAINER", "edc_connector_devstack-w0-source-1")

S3_ENDPOINT = os.environ.get("W0_S3_ENDPOINT", "http://127.0.0.1:9010")
S3_ACCESS_KEY = os.environ.get("W0_S3_ACCESS_KEY", "rustfs-admin")
S3_SECRET_KEY = os.environ.get("W0_S3_SECRET_KEY", "rustfs")
S3_BUCKET = os.environ.get("W0_S3_BUCKET", "downloads")
S3_FOLDER = os.environ.get("W0_S3_FOLDER", "anonymous")

SIZE = os.environ.get("S6_SIZE", "64MiB")
CUT_AT = int(os.environ.get("S6_CUT_AT", str(24 * 1024 * 1024)))  # ~3 parts, then break

BACKEND_HEADERS = {"Content-Type": "application/json", "X-Api-Key": API_KEY}

# Minimum backoff three attempts need at the defaults (base 1.0 s, jitter -25%):
# 0.75 s + 1.5 s. A transfer that finishes faster cannot have been retried.
NO_RETRY_WINDOW_S = float(os.environ.get("S6_NO_RETRY_WINDOW_S", "2.25"))


def log(msg):
    print(msg, flush=True)


def s3_client():
    return boto3.client(
        "s3", endpoint_url=S3_ENDPOINT,
        aws_access_key_id=S3_ACCESS_KEY, aws_secret_access_key=S3_SECRET_KEY,
        region_name="us-east-1", config=Config(signature_version="s3v4"),
    )


def expected_sha256(size_label):
    resp = requests.get(f"{SOURCE_HOST}/sha256/{size_label}", timeout=120)
    resp.raise_for_status()
    return resp.text.strip()


def source_url(size_label, **query):
    parts = [f"{k}={v}" for k, v in query.items()]
    return f"{SOURCE}/bytes/{size_label}?{'&'.join(parts)}"


def reset_source():
    subprocess.run(["docker", "restart", SOURCE_CONTAINER], check=True,
                   capture_output=True)
    time.sleep(3)


def start_transfer(suffix, size_label, url):
    tpid = f"s6-{suffix}-{uuid.uuid4().hex[:8]}"
    body = {
        "@type": "TransferProcessStarted",
        "id": tpid,
        "at": int(time.time() * 1000),
        "type": "transfer.process.started",
        "payload": {
            "transferProcessId": tpid,
            "callbackAddresses": [],
            "assetId": f"s6-{suffix}",
            "type": "HttpData",
            "contractId": f"s6-{suffix}-contract",
            "dataAddress": {
                "properties": {
                    "https://w3id.org/edc/v0.0.1/ns/type": "HttpData",
                    "https://w3id.org/edc/v0.0.1/ns/endpoint": url,
                    "https://w3id.org/edc/v0.0.1/ns/authType": "bearer",
                    "https://w3id.org/edc/v0.0.1/ns/endpointType": "http",
                    "https://w3id.org/edc/v0.0.1/ns/authorization": "test-token",
                }
            },
        },
    }
    resp = requests.post(f"{BACKEND}/edr-endpoint", headers=BACKEND_HEADERS,
                         data=json.dumps(body), timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"callback rejected: {resp.status_code} {resp.text[:300]}")
    return tpid


def wait_status(tpid, timeout_s):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        resp = requests.get(f"{BACKEND}/transfers/{tpid}", headers=BACKEND_HEADERS, timeout=30)
        resp.raise_for_status()
        status = resp.json()
        if status["state"] in ("COMPLETED", "FAILED"):
            return status
        time.sleep(0.2)
    raise TimeoutError(f"transfer {tpid} did not finish within {timeout_s}s")


def objects_for(tpid):
    client = s3_client()
    return client.list_objects_v2(Bucket=S3_BUCKET, Prefix=f"{S3_FOLDER}/transfers/{tpid}/").get("Contents", [])


def orphaned_multiparts(tpid=None):
    """In-flight multipart uploads, optionally only this transfer's.

    Filtered client-side rather than with `Prefix=`: RustFS is alpha and the
    point of the check is the multipart state, not its listing API. Scoping
    matters because an unrelated transfer running in parallel would otherwise
    fail this assertion for no reason.
    """
    client = s3_client()
    uploads = client.list_multipart_uploads(Bucket=S3_BUCKET).get("Uploads", [])
    if tpid is None:
        return uploads
    prefix = f"{S3_FOLDER}/transfers/{tpid}/"
    return [u for u in uploads if u.get("Key", "").startswith(prefix)]


def object_digest(key):
    client = s3_client()
    digest = hashlib.sha256()
    body = client.get_object(Bucket=S3_BUCKET, Key=key)["Body"]
    while True:
        chunk = body.read(1024 * 1024)
        if not chunk:
            break
        digest.update(chunk)
    return digest.hexdigest()


def cleanup(tpid):
    client = s3_client()
    for obj in objects_for(tpid):
        try:
            client.delete_object(Bucket=S3_BUCKET, Key=obj["Key"])
        except Exception:  # noqa: BLE001
            pass


def check(ok, label):
    log(f"  [{'PASS' if ok else 'FAIL'}] {label}")
    return ok


def scenario_retry_after_silent_truncation(size_label):
    """A clean EOF (source dies mid-stream) is detected and the pump is retried.

    The first /bytes/ request is cut at `CUT_AT` bytes with Content-Length set
    to the truncated size, so the client sees a legitimate EOF - no exception,
    and the truncated object would be accepted as complete without S6. The S6
    verification re-fetch (request 2) is whole, the mismatch is detected, and
    the retried pump (request 3+) stores the full payload.
    """
    log(f"\nscenario 1: silent truncation (cut after {CUT_AT}B) -> retry -> complete")
    reset_source()
    url = source_url(size_label, cut=CUT_AT, failfirst=1)
    tpid = start_transfer("cut", size_label, url)
    try:
        status = wait_status(tpid, 120)
        ok = True
        ok &= check(status["state"] == "COMPLETED",
                    f"transfer COMPLETED (got {status['state']})")
        objects = objects_for(tpid)
        ok &= check(len(objects) == 1, f"exactly one object, none truncated ({len(objects)})")
        ok &= check(status.get("verification") == "VERIFIED",
                    f"verification pass ran (verification={status.get('verification')})")
        if objects:
            digest = object_digest(objects[0]["Key"])
            ok &= check(digest == expected_sha256(size_label), "stored object sha256 matches the source")
        return ok
    finally:
        cleanup(tpid)


def scenario_retry_after_hard_break(size_label):
    """A TCP RST mid-stream (the hard break) is retried from scratch."""
    log(f"\nscenario 2: hard break (RST after {CUT_AT}B) -> retry -> complete")
    reset_source()
    url = source_url(size_label, rst=CUT_AT, failfirst=1)
    tpid = start_transfer("rst", size_label, url)
    try:
        status = wait_status(tpid, 120)
        ok = True
        ok &= check(status["state"] == "COMPLETED",
                    f"transfer COMPLETED (got {status['state']})")
        objects = objects_for(tpid)
        ok &= check(len(objects) == 1, f"exactly one object ({len(objects)})")
        ok &= check(status.get("verification") == "VERIFIED",
                    f"verification pass ran (verification={status.get('verification')})")
        if objects:
            digest = object_digest(objects[0]["Key"])
            ok &= check(digest == expected_sha256(size_label), "stored object sha256 matches the source")
        return ok
    finally:
        cleanup(tpid)


def scenario_exhaustion(size_label):
    """A provider that never recovers exhausts the attempts and fails visibly.

    Every request RSTs, so all `PUMP_RETRY_MAX_ATTEMPTS` (default 3) attempts
    fail. The task ends FAILED with the error visible on the status endpoint
    (S2), no object is stored and no multipart is left orphaned.
    """
    log(f"\nscenario 3: persistent break -> attempts exhausted -> visible FAILED, no leftovers")
    reset_source()
    url = source_url(size_label, rst=CUT_AT)
    tpid = start_transfer("exhaust", size_label, url)
    try:
        status = wait_status(tpid, 180)
        ok = True
        ok &= check(status["state"] == "FAILED", f"transfer FAILED (got {status['state']})")
        ok &= check(status.get("error", {}).get("code") == "PUMP_ERROR",
                    f"error visible on the status endpoint ({status.get('error', {}).get('code')})")
        ok &= check(not objects_for(tpid), "no object stored from failed attempts")
        ok &= check(not orphaned_multiparts(tpid), "no orphaned multipart uploads")
        return ok
    finally:
        cleanup(tpid)


def scenario_provider_error_not_stored(size_label):
    """A non-200 from the provider fails the transfer instead of being stored.

    Without the guard the pump streams whatever the provider answered - an
    error page, a 404 body - into storage and reports COMPLETED, which is the
    worst outcome of all: a transfer that looks fine and holds the wrong bytes.
    A 4xx is also definitive, so it must fail on the first attempt rather than
    burn the retry budget: `NO_RETRY_WINDOW_S` is the *minimum* backoff three
    attempts would need at the default settings (base 1.0 s, -25% jitter:
    0.75 + 1.5 s), so finishing sooner proves only one attempt was made.
    """
    log("\nscenario 4: provider answers non-200 -> fail fast, nothing stored")
    reset_source()
    tpid = start_transfer("http404", size_label, f"{SOURCE}/nope")
    try:
        started = time.monotonic()
        status = wait_status(tpid, 60)
        elapsed = time.monotonic() - started
        ok = True
        ok &= check(status["state"] == "FAILED", f"transfer FAILED (got {status['state']})")
        message = (status.get("error") or {}).get("message") or ""
        ok &= check("404" in message, f"the provider status is in the error ({message[:80]!r})")
        ok &= check(not objects_for(tpid), "no object stored from the error body")
        ok &= check(elapsed < NO_RETRY_WINDOW_S,
                    f"a 4xx is not retried (finished in {elapsed:.2f}s < {NO_RETRY_WINDOW_S}s)")
        return ok
    finally:
        cleanup(tpid)


def main():
    size_label = SIZE
    log(f"consumer-backend={BACKEND} source={SOURCE} size={size_label} cut_at={CUT_AT}")
    log(f"expected sha256 = {expected_sha256(size_label)[:16]}…")

    results = [
        scenario_retry_after_silent_truncation(size_label),
        scenario_retry_after_hard_break(size_label),
        scenario_exhaustion(size_label),
        scenario_provider_error_not_stored(size_label),
    ]
    passed = sum(1 for r in results if r)
    log(f"\nS6 resilience: {passed}/{len(results)} scenarios passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())