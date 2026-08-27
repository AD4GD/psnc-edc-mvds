#!/usr/bin/env python3
"""W0 - end-to-end transfer timing harness (DEM-686).

Repeatable measurement of how long a transfer actually takes, broken into the
buckets the transfer work is expected to move: contract negotiation, transfer
process reaching STARTED, time to first byte, the transfer itself, and - in the
Storage lane - the upload into RustFS.

Driven entirely through APIs (connector management API, consumer-backend), never
through the dashboard: the Angular frontend is being replaced, and a harness
wired to it would die with it instead of serving as an acceptance instrument for
the new one.

  bin/devstack -f w0.yaml up -d w0-source storage consumer-backend
  bin/transfer-timing --sizes 1MiB,16MiB --repeats 3
  bin/transfer-timing --sizes 16MiB --rates 0.5Mbit,1Mbit,10Mbit    # slow links
  bin/transfer-timing --summarize docs/baselines/w0-local-*.jsonl
  bin/transfer-timing --compare before.jsonl after.jsonl

Runs need the repo venv (requests, boto3):
  venv/bin/python bin/transfer-timing ...

Results: one JSON object per run, appended to docs/baselines/w0-<env>-<ts>.jsonl.
Reading the numbers: docs/transfer-timing-baseline.md.
"""

import argparse
import hashlib
import json
import os
import re
import socket
import statistics
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src" / "notebooks"))

# The API client the notebooks already use - one source of truth for request
# shapes, so the harness cannot drift from what the demo does.
from dataspace_apis import (  # noqa: E402
    create_asset,
    create_contract_definition,
    create_policy,
    delete_asset,
    delete_contract_definition,
    negotiate_contract,
)

SCHEMA = "w0-transfer-timing/1"


def env(name, default):
    return os.environ.get(name, default)


CFG = {
    "env": env("W0_ENV", "local"),
    "consumer_mgmt": env("W0_CONSUMER_MGMT", "http://consumer.connector.localhost/api/management"),
    "provider_mgmt": env("W0_PROVIDER_MGMT", "http://provider.connector.localhost/api/management"),
    "provider_protocol": env("W0_PROVIDER_PROTOCOL", "http://provider.connector.localhost/api/dsp"),
    "provider_id": env("W0_PROVIDER_ID", "did:web:provider.ih.localhost:bob"),
    "api_key": env("W0_API_KEY", "password"),
    # How the provider reaches the sized source, and how we reach it ourselves.
    "source_internal": env("W0_SOURCE_INTERNAL", "http://w0-source:8000"),
    "source_host": env("W0_SOURCE_HOST", "http://127.0.0.1:8790"),
    "backend_callback": env("W0_BACKEND_CALLBACK", "http://consumer-backend:4000/edr-endpoint"),
    "s3_endpoint": env("W0_S3_ENDPOINT", "http://127.0.0.1:9010"),
    "s3_access_key": env("W0_S3_ACCESS_KEY", "rustfs-admin"),
    "s3_secret_key": env("W0_S3_SECRET_KEY", "rustfs"),
    "s3_bucket": env("W0_S3_BUCKET", "downloads"),
    "s3_folder": env("W0_S3_FOLDER", "anonymous"),
    "traefik_container": env("W0_TRAEFIK_CONTAINER", ""),
    "backend_container": env("W0_BACKEND_CONTAINER", ""),
    "poll_interval": float(env("W0_POLL_INTERVAL", "0.1")),
    "socket_timeout": float(env("W0_SOCKET_TIMEOUT", "120")),
    "negotiation_timeout": float(env("W0_NEGOTIATION_TIMEOUT", "300")),
    "transfer_timeout": float(env("W0_TRANSFER_TIMEOUT", "180")),
}

HEADERS = {"Content-Type": "application/json", "x-api-key": CFG["api_key"]}

# Backstop for every HTTP call, including the ones inside dataspace_apis, which
# passes no timeout. Without it a connection that dies mid-run - a laptop that
# suspended, a restarted container - hangs the harness forever instead of
# failing the run. Per-recv, not total, so a long steady download is unaffected.
socket.setdefaulttimeout(CFG["socket_timeout"])

POLICY_ID = "w0-policy"
ASSET_PREFIX = "w0-"

_UNITS = {
    "b": 1, "k": 1000, "kb": 1000, "m": 1000**2, "mb": 1000**2, "g": 1000**3, "gb": 1000**3,
    "ki": 1024, "kib": 1024, "mi": 1024**2, "mib": 1024**2, "gi": 1024**3, "gib": 1024**3,
}


def parse_size(text):
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([a-zA-Z]*)\s*", text)
    if not m:
        raise ValueError(f"cannot parse size: {text!r}")
    unit = (m.group(2) or "b").lower()
    if unit not in _UNITS:
        raise ValueError(f"unknown size unit: {unit!r}")
    return int(float(m.group(1)) * _UNITS[unit])


_RATE_UNITS = {
    "": 1, "bit": 1, "bps": 1,
    "k": 1_000, "kbit": 1_000, "kbps": 1_000,
    "m": 1_000_000, "mbit": 1_000_000, "mbps": 1_000_000,
    "g": 1_000_000_000, "gbit": 1_000_000_000, "gbps": 1_000_000_000,
}

UNSHAPED = "unshaped"


def parse_rate(text):
    """Bits per second from `1Mbit`, `0.5Mbit`, `500kbit` or a raw number."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([a-zA-Z]*)\s*", text)
    if not m:
        raise ValueError(f"cannot parse rate: {text!r}")
    unit = m.group(2).lower()
    if unit not in _RATE_UNITS:
        raise ValueError(f"unknown rate unit: {unit!r}")
    return float(m.group(1)) * _RATE_UNITS[unit]


def slug(label):
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def log(msg):
    print(msg, flush=True)


# ── docker log windows ───────────────────────────────────────────────────────


def find_container(hint, explicit):
    """Locate a devstack container by name fragment.

    Optional by design: without docker (a remote environment, prod) the harness
    still produces every bucket it can measure from outside, and marks the rest
    unavailable rather than failing.
    """
    if explicit:
        return explicit
    try:
        out = subprocess.run(
            ["docker", "ps", "--filter", f"name={hint}", "--format", "{{.Names}}"],
            capture_output=True, text=True, timeout=15, check=True,
        ).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return ""
    return out[0] if out else ""


def docker_logs_since(container, since_epoch):
    if not container:
        return []
    since = datetime.fromtimestamp(since_epoch - 5, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        res = subprocess.run(
            ["docker", "logs", "--since", since, container],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return (res.stdout + res.stderr).splitlines()


def backend_phases(container, since_epoch, transfer_process_id):
    """Phase markers for one transfer, plus how many times each phase happened.

    The count matters: `consumer-backend` does the whole fetch and upload inside
    the callback request and only answers at the end, so when that outlasts the
    connector's callback timeout (~30 s) the connector retries - and the same
    transfer is fetched and uploaded again. Then the markers below interleave
    several attempts and no per-phase timing from them means anything.
    """
    phases = {}
    counts = {}
    for line in docker_logs_since(container, since_epoch):
        idx = line.find("W0_PHASE ")
        if idx < 0:
            continue
        try:
            record = json.loads(line[idx + len("W0_PHASE "):])
        except ValueError:
            continue
        if record.get("transferProcessId") != transfer_process_id:
            continue
        event = record.get("w0")
        phases[event] = record
        counts[event] = counts.get(event, 0) + 1
    return phases, counts


DID_PATH = re.compile(r"/did\.json$")

# Requests the harness itself makes while polling. They are real traffic, but
# counting them as handshake cost would be measuring the thermometer.
HARNESS_POLL = re.compile(
    r"/api/management/v3/(contractnegotiations|transferprocesses)/[^/]+/state$"
    r"|/api/management/v3/edrs/[^/]+/dataaddress$")


def traefik_window(container, start_epoch, end_epoch):
    """Requests Traefik served in a time window, from its JSON access log.

    Internal traffic is routed through Traefik on this stack (DEM-675) and
    `edc.iam.did.web.use.https=false` means did:web resolution is plain HTTP on
    port 80 - so DID document fetches show up here with real durations. That is
    what makes AC7 (share of DID resolution in the handshake) a measurement
    rather than an estimate.
    """
    requests_seen = []
    for line in docker_logs_since(container, start_epoch):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        stamp = record.get("StartUTC") or record.get("time")
        if not stamp:
            continue
        try:
            when = datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        if not (start_epoch <= when <= end_epoch):
            continue
        path = record.get("RequestPath") or ""
        requests_seen.append({
            "harness_poll": bool(HARNESS_POLL.search(path)),
            "host": record.get("RequestHost"),
            "path": record.get("RequestPath"),
            "method": record.get("RequestMethod"),
            "status": record.get("DownstreamStatus"),
            "duration_s": (record.get("Duration") or 0) / 1e9,
            "router": record.get("RouterName"),
        })
    return requests_seen


def summarize_traefik(seen):
    if not seen:
        return None
    did = [r for r in seen if r["path"] and DID_PATH.search(r["path"])]
    by_path = {}
    for r in seen:
        if r["harness_poll"]:
            continue
        key = f"{r['method']} {r['host']}{r['path']}"
        agg = by_path.setdefault(key, {"count": 0, "total_s": 0.0})
        agg["count"] += 1
        agg["total_s"] = round(agg["total_s"] + r["duration_s"], 4)
    top = sorted(by_path.items(), key=lambda kv: -kv[1]["total_s"])[:8]
    return {
        "requests": len(seen),
        "harness_polls": sum(1 for r in seen if r["harness_poll"]),
        "did_resolutions": len(did),
        "did_total_s": round(sum(r["duration_s"] for r in did), 4),
        "did_paths": sorted({f"{r['host']}{r['path']}" for r in did}),
        "top_by_time": [{"request": k, **v} for k, v in top],
        "source": "traefik-accesslog",
    }


# ── connector API ────────────────────────────────────────────────────────────


def catalog_request():
    body = {
        "@context": {"@vocab": "https://w3id.org/edc/v0.0.1/ns/"},
        "counterPartyAddress": CFG["provider_protocol"],
        "counterPartyId": CFG["provider_id"],
        "protocol": "dataspace-protocol-http",
        "querySpec": {"offset": 0, "limit": 200},
    }
    return requests.post(f"{CFG['consumer_mgmt']}/v3/catalog/request",
                         headers=HEADERS, data=json.dumps(body), timeout=120)


def _as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def offer_id_for(catalog, asset_id):
    """Offer id for an asset, tolerant of prefixed and bare JSON-LD keys."""
    for catalog_entry in _as_list(catalog):
        datasets = _as_list(catalog_entry.get("dcat:dataset") or catalog_entry.get("dataset"))
        for dataset in datasets:
            if dataset.get("@id") != asset_id:
                continue
            policies = _as_list(dataset.get("odrl:hasPolicy") or dataset.get("hasPolicy"))
            if policies:
                return policies[0].get("@id")
    return None


def get_json(url, timeout=30):
    response = requests.get(url, headers=HEADERS, timeout=timeout)
    response.raise_for_status()
    return response.json()


def poll_states(read_state, done_states, timeout, label):
    """Poll a state machine, recording every state change we observe.

    Observed, not authoritative: what we record is when the transition became
    visible on the management API, so the numbers include our poll interval and
    the connector's own state machine tick. That is the point - the tick is what
    W2 shortens, and it has to be visible to be provable.
    """
    started = time.monotonic()
    transitions = []
    current = None
    errors = 0
    while time.monotonic() - started < timeout:
        try:
            state = read_state()
        except requests.RequestException as exc:
            # A dropped keep-alive or a connector blip must not lose a run that
            # is otherwise fine; only a run of failures is a real problem.
            errors += 1
            if errors > 20:
                raise RuntimeError(f"{label}: {errors} consecutive polling failures ({exc})")
            time.sleep(max(CFG["poll_interval"], 0.5))
            continue
        errors = 0
        if state != current:
            transitions.append({"state": state, "at_s": round(time.monotonic() - started, 3)})
            current = state
        if state in done_states:
            return current, transitions, time.monotonic() - started
        time.sleep(CFG["poll_interval"])
    return current, transitions, time.monotonic() - started


def negotiate(asset_id, offer_id):
    started = time.monotonic()
    response = negotiate_contract(offer_id, CFG["consumer_mgmt"], CFG["provider_protocol"],
                                  [], HEADERS, asset_id, CFG["provider_id"])
    response.raise_for_status()
    negotiation_id = response.json()["@id"]

    def read():
        return get_json(
            f"{CFG['consumer_mgmt']}/v3/contractnegotiations/{negotiation_id}/state").get("state")

    state, transitions, _ = poll_states(read, {"FINALIZED", "TERMINATED"},
                                        CFG["negotiation_timeout"], "negotiation")
    elapsed = time.monotonic() - started
    agreement_id = None
    if state == "FINALIZED":
        agreement_id = get_json(
            f"{CFG['consumer_mgmt']}/v3/contractnegotiations/{negotiation_id}"
        ).get("contractAgreementId")
    return {
        "negotiation_id": negotiation_id,
        "state": state,
        "transitions": transitions,
        "elapsed_s": round(elapsed, 3),
        "agreement_id": agreement_id,
    }


def start_transfer(asset_id, agreement_id, callback_url):
    """Request a consumer-pull transfer; `callback_url` None means no callback at all.

    The Local lane needs no callback: the EDR lands in the consumer's own store and
    is read from `/v3/edrs/{id}/dataaddress`. Sending the dummy callback the notebook
    uses (the management API's own `/v3/edrs`) makes the connector POST an event to a
    query endpoint and log SEVERE 404 on every single transfer - noise that looks
    exactly like a real failure when someone reads those logs later.
    """
    body = {
        "@context": {"@vocab": "https://w3id.org/edc/v0.0.1/ns/"},
        "connectorId": CFG["provider_id"],
        "counterPartyAddress": CFG["provider_protocol"],
        "contractId": agreement_id,
        "assetId": asset_id,
        "protocol": "dataspace-protocol-http",
        "transferType": "HttpData-PULL",
        "dataDestination": {"type": "HttpProxy"},
    }
    if callback_url:
        body["callbackAddresses"] = [
            {"events": ["transfer.process.started"], "uri": callback_url,
             # S2 (DEM-699): the callback route is authed; EDC forwards the
             # header named by authKey, resolving the value from the consumer
             # connector's vault under authCodeId.
             "authKey": "X-Api-Key",
             "authCodeId": "consumer-callback-api-key"}]

    started = time.monotonic()
    response = requests.post(f"{CFG['consumer_mgmt']}/v3/transferprocesses",
                             headers=HEADERS, data=json.dumps(body), timeout=60)
    response.raise_for_status()
    transfer_id = response.json()["@id"]

    def read():
        return get_json(
            f"{CFG['consumer_mgmt']}/v3/transferprocesses/{transfer_id}/state").get("state")

    state, transitions, _ = poll_states(read, {"STARTED", "COMPLETED", "TERMINATED"},
                                        CFG["transfer_timeout"], "transfer")
    return {
        "transfer_process_id": transfer_id,
        "state": state,
        "transitions": transitions,
        "elapsed_s": round(time.monotonic() - started, 3),
    }


def wait_for_edr(transfer_id, timeout=180):
    """Wait for the EDR to land in the consumer's store.

    Usually 6 ms after STARTED, but observed taking tens of seconds now and then,
    so the timeout is generous: losing a 5-minute run to an impatient poll is the
    worse failure.
    """
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        # The EDR can lag STARTED by a tick, and until it lands the management
        # API answers 404 - that is "not yet", not a failure.
        try:
            data_address = get_json(f"{CFG['consumer_mgmt']}/v3/edrs/{transfer_id}/dataaddress")
        except requests.RequestException:
            time.sleep(max(CFG["poll_interval"], 0.2))
            continue
        endpoint = data_address.get("endpoint") or data_address.get(
            "https://w3id.org/edc/v0.0.1/ns/endpoint")
        if endpoint:
            authorization = data_address.get("authorization") or data_address.get(
                "https://w3id.org/edc/v0.0.1/ns/authorization")
            return endpoint, authorization, time.monotonic() - started
        time.sleep(CFG["poll_interval"])
    raise TimeoutError(f"no EDR for {transfer_id} within {timeout}s")


def download(endpoint, authorization, throttle_bps=None):
    """Pull the payload through the connector public API, timing and hashing it.

    With `throttle_bps` the reads are paced, which is what a slow client link
    looks like from this side: the socket buffer fills, TCP applies backpressure
    upstream, and whatever the connector does about it shows up in the numbers.
    """
    digest = hashlib.sha256()
    total = 0
    # ~20 reads per second at the target rate, so pacing is smooth not bursty.
    read_size = (1024 * 256 if not throttle_bps
                 else max(4096, min(1024 * 256, int(throttle_bps / 8 / 20))))
    started = time.monotonic()
    with requests.get(endpoint, headers={"Authorization": authorization},
                      stream=True, timeout=(30, 600)) as response:
        status = response.status_code
        content_type = response.headers.get("content-type")
        content_length = response.headers.get("content-length")
        first_byte_s = None
        for chunk in response.iter_content(read_size):
            if not chunk:
                continue
            if first_byte_s is None:
                first_byte_s = time.monotonic() - started
            digest.update(chunk)
            total += len(chunk)
            if throttle_bps:
                due = started + (total * 8) / throttle_bps
                delay = due - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
    finished = time.monotonic() - started
    return {
        "status": status,
        "content_type": content_type,
        "content_length_header": content_length,
        "ttfb_s": round(first_byte_s, 4) if first_byte_s is not None else None,
        "body_s": round(finished - (first_byte_s or 0), 4),
        "total_s": round(finished, 4),
        "bytes": total,
        "sha256": digest.hexdigest(),
    }


# ── storage lane ─────────────────────────────────────────────────────────────


def s3_client():
    import boto3
    from botocore.client import Config as BotoConfig
    return boto3.client(
        "s3", endpoint_url=CFG["s3_endpoint"],
        aws_access_key_id=CFG["s3_access_key"], aws_secret_access_key=CFG["s3_secret_key"],
        region_name="us-east-1", config=BotoConfig(signature_version="s3v4"),
    )


def wait_for_new_object(prefix, since_epoch, timeout, exclude=frozenset()):
    """Wait for an object under `prefix` newer than `since_epoch`, return its key.

    Completion signal for the Storage lane, replacing a poll of `docker logs`:
    an S3 listing costs milliseconds, while each `docker logs` call costs seconds
    and would land inside the measured total. The phase markers are then read
    once, after the fact.
    """
    client = s3_client()
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        try:
            listing = client.list_objects_v2(Bucket=CFG["s3_bucket"], Prefix=prefix)
        except Exception:  # noqa: BLE001 - bucket may not exist yet
            listing = {}
        # A 5 s lookback tolerates S3 clock skew, but objects accumulate across
        # consecutive runs in one invocation, and runs are fast enough (a few
        # seconds) that a stale object from the previous run lands inside it.
        # Excluding keys already consumed keeps each run honest about its own
        # object (W2 shortened the tick; without this the harness picked up the
        # previous run's object and reported a key mismatch).
        fresh = [o for o in listing.get("Contents", [])
                 if o["Key"] not in exclude
                 and o["LastModified"].timestamp() >= since_epoch - 5]
        if fresh:
            newest = max(fresh, key=lambda o: o["LastModified"])
            return newest["Key"], round(time.monotonic() - started, 3)
        time.sleep(0.25)
    return None, round(time.monotonic() - started, 3)


def wait_for_object(key, timeout):
    client = s3_client()
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        try:
            head = client.head_object(Bucket=CFG["s3_bucket"], Key=key)
            return {"visible_after_s": round(time.monotonic() - started, 3),
                    "content_length": head["ContentLength"],
                    "content_type": head.get("ContentType")}
        except Exception:  # noqa: BLE001 - any miss means "not there yet"
            time.sleep(0.5)
    return None


def object_digest(key):
    client = s3_client()
    digest = hashlib.sha256()
    body = client.get_object(Bucket=CFG["s3_bucket"], Key=key)["Body"]
    while True:
        chunk = body.read(1024 * 1024)
        if not chunk:
            break
        digest.update(chunk)
    return digest.hexdigest()


# ── setup ────────────────────────────────────────────────────────────────────


def expected_digest(size_label):
    response = requests.get(f"{CFG['source_host']}/sha256/{size_label}", timeout=300)
    response.raise_for_status()
    return response.text.strip()


def asset_id_for(size_label, rate_label):
    base = f"{ASSET_PREFIX}{slug(size_label)}"
    return base if rate_label == UNSHAPED else f"{base}-{slug(rate_label)}"


def ensure_fixtures(size_labels, rate_labels):
    """Create the policy and one asset per (size, link rate), with its contract definition.

    A shaped asset differs from an unshaped one only by `?rate=` on its baseUrl,
    so the pacing happens at the provider and reaches both lanes unchanged.

    Idempotent: a 409 means it already exists, which is the normal case on every
    run after the first.
    """
    created = create_policy(POLICY_ID, CFG["provider_mgmt"], HEADERS, permissions=[])
    if created.status_code not in (200, 409):
        raise RuntimeError(f"policy {POLICY_ID}: {created.status_code} {created.text[:300]}")

    assets = {}
    for label in size_labels:
        for rate_label in rate_labels:
            asset_id = asset_id_for(label, rate_label)
            base_url = f"{CFG['source_internal']}/bytes/{label}"
            if rate_label != UNSHAPED:
                base_url = f"{base_url}?rate={rate_label}"
            response = create_asset(
                asset_id, CFG["provider_mgmt"], HEADERS,
                asset_name=f"W0 timing {label} @ {rate_label}",
                content_type="application/octet-stream", baseUrl=base_url,
                additional_metadata={"w0": "timing-harness", "sizeLabel": label,
                                    "linkRate": rate_label},
            )
            if response.status_code not in (200, 409):
                raise RuntimeError(f"asset {asset_id}: {response.status_code} {response.text[:300]}")
            definition = create_contract_definition(f"{asset_id}-cdef", CFG["provider_mgmt"],
                                                    asset_id, POLICY_ID, HEADERS)
            if definition.status_code not in (200, 409):
                raise RuntimeError(f"cdef {asset_id}: {definition.status_code} {definition.text[:300]}")
            assets[(label, rate_label)] = asset_id
            log(f"  fixture {asset_id} -> {base_url}")
    return assets


def cleanup_fixtures(size_labels, rate_labels):
    for label in size_labels:
        for rate_label in rate_labels:
            asset_id = asset_id_for(label, rate_label)
            delete_contract_definition(f"{asset_id}-cdef", CFG["provider_mgmt"], HEADERS)
            delete_asset(asset_id, CFG["provider_mgmt"], HEADERS)
            log(f"  removed {asset_id}")


# ── one run ──────────────────────────────────────────────────────────────────


def run_once(lane, size_label, size_bytes, asset_id, run_index, containers, verify_storage_digest,
             expected_sha256=None, rate_label=UNSHAPED, throttle_bps=None,
             throttle_label="", seen_objects=None):
    record = {
        "schema": SCHEMA,
        "env": CFG["env"],
        "lane": lane,
        "size_label": size_label,
        "size_bytes": size_bytes,
        # Client-side pacing is a link rate too, so it belongs in the same column -
        # otherwise a throttled run reads as unshaped in every summary.
        "link_rate": (throttle_label if throttle_bps else rate_label),
        "shaping": ("client" if throttle_bps else
                    ("source" if rate_label != UNSHAPED else None)),
        "run": run_index,
        "asset_id": asset_id,
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "poll_interval_s": CFG["poll_interval"],
        "phases": {},
        "ok": False,
        "error": None,
    }
    wall_start = time.time()
    run_start = time.monotonic()

    try:
        t = time.monotonic()
        catalog = catalog_request()
        catalog.raise_for_status()
        record["phases"]["catalog_request_s"] = round(time.monotonic() - t, 3)
        offer = offer_id_for(catalog.json(), asset_id)
        if not offer:
            raise RuntimeError(f"asset {asset_id} not offered in the provider catalog")

        negotiation = negotiate(asset_id, offer)
        record["negotiation"] = negotiation
        record["phases"]["negotiation_s"] = negotiation["elapsed_s"]
        if negotiation["state"] != "FINALIZED" or not negotiation["agreement_id"]:
            raise RuntimeError(f"negotiation ended in {negotiation['state']}")
        negotiation_end = time.time()

        callback = None if lane == "local" else CFG["backend_callback"]
        transfer = start_transfer(asset_id, negotiation["agreement_id"], callback)
        record["transfer"] = transfer
        record["transfer_process_id"] = transfer["transfer_process_id"]
        record["phases"]["request_to_started_s"] = transfer["elapsed_s"]
        if transfer["state"] != "STARTED":
            raise RuntimeError(f"transfer ended in {transfer['state']}")

        if lane == "local":
            endpoint, authorization, edr_wait = wait_for_edr(transfer["transfer_process_id"])
            record["phases"]["started_to_edr_s"] = round(edr_wait, 3)
            result = download(endpoint, authorization, throttle_bps)
            record["download"] = result
            record["phases"]["ttfb_s"] = result["ttfb_s"]
            record["phases"]["body_s"] = result["body_s"]
            record["bytes"] = result["bytes"]
            # None, not True, when there is nothing to compare against - an
            # unchecked payload must not read as a verified one.
            record["expected_sha256"] = expected_sha256
            record["sha256_ok"] = (None if not expected_sha256
                                   else result["sha256"] == expected_sha256)
            if record["sha256_ok"] is False:
                raise RuntimeError("sha256 mismatch: payload differs from the source")
        else:
            # Room for the payload to arrive at the shaped rate, plus slack.
            rate_bps = None if rate_label == UNSHAPED else parse_rate(rate_label)
            transfer_budget = (size_bytes * 8 / rate_bps) * 1.5 if rate_bps else 0
            budget = max(120.0, 30.0 + size_bytes / (1024 * 1024), 60.0 + transfer_budget)

            # Object key is {participant}/transfers/{transferProcessId}/{asset}-{ts}{ext}
            # scoping the prefix to the transfer id keeps each run looking at exactly its own object.
            prefix = f"{CFG['s3_folder']}/transfers/{transfer['transfer_process_id']}/"
            key, waited = wait_for_new_object(prefix, wall_start, budget, exclude=seen_objects or frozenset())
            if seen_objects is not None and key is not None:
                seen_objects.add(key)
            record["phases"]["started_to_object_s"] = waited
            if not key:
                raise RuntimeError(
                    f"no new object under {CFG['s3_bucket']}/{prefix} within {budget:.0f}s")

            # Phases are read once the object is there, so the cost of shelling
            # out to docker stays outside the measured window.
            phases, counts = {}, {}
            for _ in range(5):
                phases, counts = backend_phases(containers["backend"], wall_start,
                                                transfer["transfer_process_id"])
                if "upload_done" in phases:
                    break
                time.sleep(1.0)
            record["backend_phases"] = {k: v for k, v in phases.items()}
            record["backend_attempts"] = counts.get("callback_received", 0)
            if "upload_done" not in phases:
                raise RuntimeError(
                    f"object {key} landed but consumer-backend reported no upload_done "
                    f"(phases seen: {sorted(phases) or 'none'})")
            if record["backend_attempts"] > 1:
                raise RuntimeError(
                    f"the connector delivered this callback {record['backend_attempts']}x - "
                    f"consumer-backend fetched and uploaded the payload "
                    f"{counts.get('upload_done', 0)}x. The handler outlasted the connector's "
                    "callback timeout; per-phase timings interleave attempts and are not usable")

            fetch_start = phases.get("provider_fetch_start", {}).get("ts")
            first_byte = phases.get("provider_first_byte", {})
            fetch_done = phases.get("provider_fetch_done", {})
            upload_done = phases["upload_done"]
            record["phases"]["callback_to_fetch_start_s"] = (
                round(fetch_start - phases["callback_received"]["ts"], 3)
                if fetch_start and "callback_received" in phases else None)
            record["phases"]["ttfb_s"] = first_byte.get("elapsed_s")
            record["phases"]["backend_fetch_s"] = fetch_done.get("elapsed_s")
            record["phases"]["upload_s"] = upload_done.get("elapsed_s")
            record["bytes"] = upload_done.get("bytes")

            logged_key = upload_done.get("key")
            if logged_key and logged_key != key:
                raise RuntimeError(f"object {key} does not match logged key {logged_key}")
            record["object_key"] = key
            visible = wait_for_object(key, timeout=60)
            record["object"] = visible
            if not visible:
                raise RuntimeError(
                    f"object {CFG['s3_bucket']}/{key} not readable at {CFG['s3_endpoint']} "
                    "within 60s (is the S3 port published? see compose/w0.yaml)")
            if visible["content_length"] != size_bytes:
                raise RuntimeError(
                    f"object is {visible['content_length']} B, expected {size_bytes} B")
            if verify_storage_digest:
                record["storage_sha256"] = object_digest(key)
                record["sha256_ok"] = (None if not expected_sha256
                                       else record["storage_sha256"] == expected_sha256)
                if record["sha256_ok"] is False:
                    raise RuntimeError("sha256 mismatch: object in RustFS differs from the source")

        end = time.time()
        did = summarize_traefik(traefik_window(containers["traefik"], wall_start, end))
        record["did"] = did
        record["phases"]["total_s"] = round(time.monotonic() - run_start, 3)
        # Throughput over the byte-moving phase only: the payload leg in the
        # Local lane, the provider fetch in the Storage lane. Dividing by the
        # run total would bury it under a constant handshake.
        seconds = (record["phases"].get("body_s") if lane == "local"
                   else record["phases"].get("backend_fetch_s"))
        if record.get("bytes") and seconds:
            record["throughput_mib_s"] = round(record["bytes"] / seconds / (1024 * 1024), 2)
        record["negotiation_window"] = {
            "did_share_of_negotiation": None if not (did and negotiation["elapsed_s"]) else
            round(did["did_total_s"] / negotiation["elapsed_s"], 4),
            "negotiation_ended_at": negotiation_end,
        }
        record["ok"] = True
    except Exception as exc:  # noqa: BLE001 - a failed run is a result, not a crash
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["phases"]["total_s"] = round(time.monotonic() - run_start, 3)

    # time.monotonic() does not advance while the machine is asleep, so a run
    # that spanned a suspend reports phase times shorter than the wall clock.
    # Flag it instead of quietly publishing a number that never happened.
    skew = (time.time() - wall_start) - (time.monotonic() - run_start)
    record["clock_skew_s"] = round(skew, 3)
    if skew > 2.0:
        record["ok"] = False
        record["error"] = (f"wall clock ran {skew:.0f}s ahead of the monotonic clock - "
                           "the machine most likely suspended mid-run; timings are not usable")

    return record


# ── reporting ────────────────────────────────────────────────────────────────

BUCKETS = ["catalog_request_s", "negotiation_s", "request_to_started_s", "started_to_edr_s",
           "ttfb_s", "body_s", "callback_to_fetch_start_s", "backend_fetch_s", "upload_s",
           "started_to_object_s", "total_s"]


def load_runs(paths):
    runs = []
    for path in paths:
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if line:
                runs.append(json.loads(line))
    return runs


def grouped(runs):
    groups = {}
    for run in runs:
        key = (run["lane"], run["size_label"], run.get("link_rate") or UNSHAPED)
        groups.setdefault(key, []).append(run)
    return groups


def median_of(runs, bucket):
    values = [r["phases"].get(bucket) for r in runs if r.get("ok")]
    values = [v for v in values if isinstance(v, (int, float))]
    return round(statistics.median(values), 3) if values else None


def print_summary(runs):
    groups = grouped(runs)
    active = [b for b in BUCKETS if any(median_of(v, b) is not None for v in groups.values())]
    shaped = any(k[2] != UNSHAPED for k in groups)
    header = (["lane", "size"] + (["link"] if shaped else []) + ["n", "ok"]
              + [b.removesuffix("_s") for b in active] + ["MiB/s"])
    rows = [header]
    for (lane, size, rate), group in sorted(
            groups.items(), key=lambda kv: (kv[0][0], group_size(kv[1]), rate_order(kv[0][2]))):
        ok = [r for r in group if r.get("ok")]
        throughput = [r.get("throughput_mib_s") for r in ok if r.get("throughput_mib_s")]
        rows.append([lane, size] + ([rate] if shaped else [])
                    + [str(len(group)), f"{len(ok)}/{len(group)}"]
                    + [fmt(median_of(group, b)) for b in active]
                    + [fmt(round(statistics.median(throughput), 2) if throughput else None)])
    widths = [max(len(r[i]) for r in rows) for i in range(len(header))]
    for i, row in enumerate(rows):
        left = 3 if shaped else 2
        print("  ".join(cell.rjust(widths[j]) if j >= left else cell.ljust(widths[j])
                        for j, cell in enumerate(row)))
        if i == 0:
            print("  ".join("-" * w for w in widths))

    verified = [r for r in runs if r.get("sha256_ok") is True]
    unchecked = [r for r in runs if r.get("ok") and r.get("sha256_ok") is None]
    print(f"\nintegrity: {len(verified)}/{len(runs)} runs sha256-verified against the source"
          + (f", {len(unchecked)} unchecked" if unchecked else ""))

    duplicated = [r for r in runs if (r.get("backend_attempts") or 0) > 1]
    if duplicated:
        print("\nduplicate callback delivery - the payload was transferred more than once:")
        for r in duplicated:
            print(f"  {r['lane']:8s} {r['size_label']:8s} {r.get('link_rate', UNSHAPED):9s} "
                  f"{r['backend_attempts']}x")

    failed = [r for r in runs if not r.get("ok")]
    if failed:
        print("\nfailed runs:")
        for r in failed:
            print(f"  {r['lane']:8s} {r['size_label']:8s} {r.get('link_rate', UNSHAPED):9s} "
                  f"run {r['run']}: {r['error']}")


def group_size(group):
    return group[0]["size_bytes"]


def rate_order(rate_label):
    """Slowest link first, unshaped last - that is the order people read."""
    if rate_label == UNSHAPED:
        return float("inf")
    try:
        return parse_rate(rate_label)
    except ValueError:
        return float("inf")


def fmt(value):
    return "-" if value is None else f"{value:g}"


def print_did(runs):
    entries = [r["did"] for r in runs if r.get("did")]
    if not entries:
        print("\nDID resolution: no Traefik access log available (docker unreachable, or "
              "--accesslog.format=json missing in compose/traefik.yaml)")
        return
    resolutions = [e["did_resolutions"] for e in entries]
    totals = [e["did_total_s"] for e in entries]
    print(f"\nDID resolution per run (Traefik access log, {len(entries)} runs): "
          f"median {statistics.median(resolutions):g} requests, "
          f"median {statistics.median(totals):.4f} s total")
    shares = [r["negotiation_window"]["did_share_of_negotiation"] for r in runs
              if r.get("negotiation_window", {}).get("did_share_of_negotiation") is not None]
    if shares:
        print(f"  share of negotiation wall time: median {statistics.median(shares) * 100:.2f}%")
    paths = sorted({p for e in entries for p in e.get("did_paths", [])})
    if paths:
        print("  documents fetched: " + ", ".join(paths))


def print_compare(before_runs, after_runs):
    before, after = grouped(before_runs), grouped(after_runs)
    print(f"{'lane/size':22s} {'bucket':26s} {'before':>10s} {'after':>10s} {'delta':>10s}")
    print("-" * 82)
    for key in sorted(set(before) & set(after)):
        for bucket in BUCKETS:
            b, a = median_of(before[key], bucket), median_of(after[key], bucket)
            if b is None and a is None:
                continue
            delta = "-" if (b is None or a is None) else f"{a - b:+.3f}"
            label = "/".join(k for k in key if k != UNSHAPED)
            print(f"{label:22s} {bucket:26s} {fmt(b):>10s} {fmt(a):>10s} {delta:>10s}")
    only = (set(before) ^ set(after))
    if only:
        print("\nnot in both files: "
              + ", ".join("/".join(k for k in key if k != UNSHAPED) for key in sorted(only)))


# ── main ─────────────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(description="W0 end-to-end transfer timing harness")
    parser.add_argument("--sizes", default="1MiB,16MiB",
                        help="comma-separated payload sizes, e.g. 1MiB,16MiB,64MiB,256MiB")
    parser.add_argument("--repeats", type=int, default=3, help="runs per lane and size")
    parser.add_argument("--rates", default="",
                        help="link speeds to shape the provider side to, e.g. 0.5Mbit,1Mbit,10Mbit; "
                             "empty means unshaped")
    parser.add_argument("--throttle", default="",
                        help="pace the harness's own reads instead (local lane only) - this is what "
                             "a slow client link looks like, not a slow provider")
    parser.add_argument("--lanes", default="local,storage",
                        help="local (browser pulls from the EDR) and/or storage (via consumer-backend)")
    parser.add_argument("--out", default=str(REPO_ROOT / "docs" / "baselines"),
                        help="directory for the JSONL result file")
    parser.add_argument("--label", default="", help="suffix for the result file name")
    parser.add_argument("--verify-storage-digest", action="store_true",
                        help="re-download the uploaded object and hash it (slow for large sizes)")
    parser.add_argument("--setup-only", action="store_true", help="create fixtures and exit")
    parser.add_argument("--cleanup", action="store_true", help="delete fixtures and exit")
    parser.add_argument("--summarize", nargs="+", metavar="FILE", help="print a summary of result files")
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"),
                        help="compare medians of two result files")
    args = parser.parse_args()

    if args.summarize:
        runs = load_runs(args.summarize)
        print_summary(runs)
        print_did(runs)
        return 0
    if args.compare:
        print_compare(load_runs([args.compare[0]]), load_runs([args.compare[1]]))
        return 0

    size_labels = [s.strip() for s in args.sizes.split(",") if s.strip()]
    sizes = {label: parse_size(label) for label in size_labels}
    rate_labels = [r.strip() for r in args.rates.split(",") if r.strip()] or [UNSHAPED]
    for rate in rate_labels:
        if rate != UNSHAPED:
            parse_rate(rate)
    throttle_bps = parse_rate(args.throttle) if args.throttle else None
    if throttle_bps and "storage" in args.lanes:
        log("NOTE: --throttle paces this process, so it only shapes the local lane; "
            "the storage lane runs unshaped (use --rates for both)")
    lanes = [l.strip() for l in args.lanes.split(",") if l.strip()]
    for lane in lanes:
        if lane not in ("local", "storage"):
            parser.error(f"unknown lane: {lane}")

    if args.cleanup:
        cleanup_fixtures(size_labels, rate_labels)
        return 0

    log(f"env={CFG['env']} consumer={CFG['consumer_mgmt']}")
    log("fixtures:")
    assets = ensure_fixtures(size_labels, rate_labels)
    if args.setup_only:
        return 0

    containers = {
        "traefik": find_container("traefik", CFG["traefik_container"]),
        "backend": find_container("consumer-backend", CFG["backend_container"]),
    }
    log(f"containers: traefik={containers['traefik'] or '-'} "
        f"consumer-backend={containers['backend'] or '-'}")
    if "storage" in lanes and not containers["backend"]:
        log("WARNING: no consumer-backend container - the storage lane cannot be measured")

    digests = {}
    for label in size_labels:
        try:
            digests[label] = expected_digest(label)
        except requests.RequestException as exc:
            log(f"WARNING: no expected digest for {label} ({exc}); integrity unchecked")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = f"-{slug(args.label)}" if args.label else ""
    out_path = out_dir / f"w0-{CFG['env']}-{stamp}{suffix}.jsonl"
    log(f"results: {out_path}")

    runs = []
    for lane in lanes:
        for label in size_labels:
            for rate in rate_labels:
                seen_objects = set()
                for index in range(1, args.repeats + 1):
                    at = "" if rate == UNSHAPED else f" @ {rate}"
                    if throttle_bps and lane == "local":
                        at += f" (client {args.throttle})"
                    log(f"\n[{lane}] {label}{at} run {index}/{args.repeats}")
                    record = run_once(
                        lane, label, sizes[label], assets[(label, rate)], index, containers,
                        args.verify_storage_digest, digests.get(label), rate,
                        throttle_bps if lane == "local" else None, args.throttle,
                        seen_objects)
                    with out_path.open("a") as handle:
                        handle.write(json.dumps(record) + "\n")
                    runs.append(record)
                    phases = record["phases"]
                    if record["ok"]:
                        log(f"  ok  total={phases.get('total_s')}s "
                            f"negotiation={phases.get('negotiation_s')}s "
                            f"ttfb={phases.get('ttfb_s')}s "
                            f"body={phases.get('body_s') or phases.get('backend_fetch_s')}s "
                            f"upload={phases.get('upload_s', '-')}s")
                    else:
                        log(f"  FAIL {record['error']}")

    print()
    print_summary(runs)
    print_did(runs)
    print(f"\nwritten: {out_path}")
    return 0 if all(r["ok"] for r in runs) else 1


if __name__ == "__main__":
    sys.exit(main())
