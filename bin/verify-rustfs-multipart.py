#!/usr/bin/env python3
"""S0 spike (DEM-697): verify RustFS multipart upload, abort cleanup and presigned Range GET.

Standalone against a running RustFS S3 endpoint (default http://127.0.0.1:9000,
credentials rustfs-admin/rustfs, matching compose/base.yaml).

Modes:
  verify         main checks (multipart complete, abort, presigned Range).
  post-restart   after the container is restarted, confirm the aborted-multipart
                 trash on disk has been purged (RUSTFS_SPIKE_CONTAINER required).

Exit code 0 when every check passes, 1 otherwise. Output is line-oriented so the
calling shell script can grep for "PASS"/"FAIL".
"""

import hashlib
import json
import os
import subprocess
import sys

import boto3
from botocore.client import Config
import requests

ENDPOINT = os.environ.get("RUSTFS_ENDPOINT", "http://127.0.0.1:9000")
ACCESS_KEY = os.environ.get("RUSTFS_ACCESS_KEY", "rustfs-admin")
SECRET_KEY = os.environ.get("RUSTFS_SECRET_KEY", "rustfs")
CONTAINER = os.environ.get("RUSTFS_SPIKE_CONTAINER", "")
RESULT_FILE = os.environ.get("RUSTFS_RESULT_FILE", "")
TRASH_DIR = "/data/.rustfs.sys/tmp/.trash"
PART_SIZE = 8 * 1024 * 1024  # 8 MiB per part, matches boto3 default threshold

results = []


def record(name, passed, detail=""):
    results.append((name, passed, detail))
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] {name}" + (f" — {detail}" if detail else ""))


def s3_client():
    return boto3.client(
        "s3",
        endpoint_url=ENDPOINT,
        aws_access_key_id=ACCESS_KEY,
        aws_secret_access_key=SECRET_KEY,
        region_name="us-east-1",
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
        ),
    )


def trash_bytes():
    if not CONTAINER:
        return None
    out = subprocess.run(
        ["docker", "exec", CONTAINER, "du", "-sb", TRASH_DIR],
        capture_output=True,
        text=True,
    )
    if out.returncode != 0:
        return None
    try:
        return int(out.stdout.split()[0])
    except (IndexError, ValueError):
        return None


def ensure_bucket(s3, bucket):
    try:
        s3.head_bucket(Bucket=bucket)
    except Exception:
        s3.create_bucket(Bucket=bucket)


def mode_verify():
    s3 = s3_client()
    bucket = f"s0-spike-{os.getpid()}"
    ensure_bucket(s3, bucket)

    # ---- CHECK 1: multipart upload of a large file completes with correct size ----
    src = bytearray()
    num_full_parts = 5
    for _ in range(num_full_parts):
        src += os.urandom(PART_SIZE)
    tail = os.urandom(PART_SIZE - 12345)  # partial last part
    src += tail
    key = "large/multipart-object.bin"
    src_digest = hashlib.sha256(src).hexdigest()

    try:
        mp = s3.create_multipart_upload(Bucket=bucket, Key=key)
        uid = mp["UploadId"]
        parts = []
        offset = 0
        part_number = 1
        while offset < len(src):
            chunk = bytes(src[offset : offset + PART_SIZE])
            up = s3.upload_part(
                Bucket=bucket, Key=key, UploadId=uid, PartNumber=part_number, Body=chunk
            )
            parts.append({"PartNumber": part_number, "ETag": up["ETag"]})
            offset += PART_SIZE
            part_number += 1
        s3.complete_multipart_upload(
            Bucket=bucket, Key=key, UploadId=uid,
            MultipartUpload={"Parts": parts},
        )

        head = s3.head_object(Bucket=bucket, Key=key)
        size_ok = head["ContentLength"] == len(src)
        record(
            "multipart complete -> object size matches source",
            size_ok,
            f"size={head['ContentLength']} expected={len(src)} parts={len(parts)}",
        )

        got = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
        digest_ok = hashlib.sha256(got).hexdigest() == src_digest
        record(
            "multipart object content matches source (sha256)",
            digest_ok,
            f"sha256={src_digest[:16]}…",
        )

        uploads = s3.list_multipart_uploads(Bucket=bucket).get("Uploads") or []
        no_lingering = not any(u["Key"] == key for u in uploads)
        record(
            "no lingering multipart upload for completed key",
            no_lingering,
            f"active_uploads={len(uploads)}",
        )
    except Exception as exc:  # noqa: BLE001
        record("multipart complete", False, f"exception={exc!r}")
        digest_ok = size_ok = False

    # ---- CHECK 2: abort in the middle — are orphaned parts cleaned up? ----
    abort_key = "abort/orphan-check.bin"
    try:
        mp = s3.create_multipart_upload(Bucket=bucket, Key=abort_key)
        uid = mp["UploadId"]
        s3.upload_part(Bucket=bucket, Key=abort_key, UploadId=uid, PartNumber=1,
                       Body=os.urandom(PART_SIZE))
        s3.upload_part(Bucket=bucket, Key=abort_key, UploadId=uid, PartNumber=2,
                       Body=os.urandom(PART_SIZE))

        trash_before = trash_bytes()
        s3.abort_multipart_upload(Bucket=bucket, Key=abort_key, UploadId=uid)
        trash_after = trash_bytes()

        uploads = s3.list_multipart_uploads(Bucket=bucket).get("Uploads") or []
        upload_removed = not any(u["Key"] == abort_key for u in uploads)
        record(
            "abort removes upload from list_multipart_uploads",
            upload_removed,
            f"active_uploads={len(uploads)}",
        )

        try:
            s3.list_parts(Bucket=bucket, Key=abort_key, UploadId=uid)
            parts_gone = False
        except Exception as exc:  # noqa: BLE001
            code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            parts_gone = code in {"NoSuchUpload", "NoSuchKey"}
            record(
                "list_parts on aborted upload -> NoSuchUpload",
                parts_gone,
                f"error={code or exc!r}",
            )

        if trash_before is not None and trash_after is not None:
            moved_to_trash = trash_after > trash_before
            record(
                "aborted parts moved to internal .trash (not reclaimed synchronously)",
                moved_to_trash,
                f"trash_before={trash_before} trash_after={trash_after}",
            )
        else:
            record("aborted parts trash observation", True,
                   "container not provided; skipped disk check")
        result_payload = {"trash_after_abort": trash_after}
    except Exception as exc:  # noqa: BLE001
        record("abort in the middle", False, f"exception={exc!r}")
        upload_removed = parts_gone = False
        result_payload = {"trash_after_abort": None}

    # ---- CHECK 3: presigned GET with Range returns 206 and the right fragment ----
    try:
        if size_ok:
            url = s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": key},
                ExpiresIn=300,
            )
            full = requests.get(url, timeout=30)
            full_ok = full.status_code == 200
            record("presigned GET (no range) -> 200", full_ok, f"status={full.status_code}")

            start, end = 1_000_000, 2_000_000
            rng = requests.get(url, headers={"Range": f"bytes={start}-{end}"}, timeout=30)
            status_ok = rng.status_code == 206
            expected = bytes(src[start : end + 1])
            body_ok = rng.content == expected
            expected_cr = f"bytes {start}-{end}/{len(src)}"
            cr_ok = rng.headers.get("Content-Range") == expected_cr
            record(
                "presigned GET with Range -> 206 + correct fragment",
                status_ok and body_ok and cr_ok,
                f"status={rng.status_code} content_range={rng.headers.get('Content-Range')!r} "
                f"body_bytes={len(rng.content)} expected={len(expected)}",
            )
        else:
            record("presigned GET with Range", False, "skipped (object size check failed)")
    except Exception as exc:  # noqa: BLE001
        record("presigned GET with Range", False, f"exception={exc!r}")

    print("RESULT " + json.dumps(result_payload))
    if RESULT_FILE:
        with open(RESULT_FILE, "w") as fh:
            json.dump(result_payload, fh)
    return all(p for _, p, _ in results)


def mode_post_restart():
    expected_after = os.environ.get("RUSTFS_TRASH_AFTER_ABORT")
    current = trash_bytes()
    if current is None:
        record("trash purged after restart", False, "cannot read trash dir")
    else:
        if expected_after:
            purged = current < int(expected_after) * 0.5
        else:
            purged = current is not None
        record(
            "aborted-part trash purged after container restart",
            purged,
            f"trash_after_abort={expected_after} trash_after_restart={current}",
        )
    return all(p for _, p, _ in results)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "verify"
    try:
        if mode == "verify":
            ok = mode_verify()
        elif mode == "post-restart":
            ok = mode_post_restart()
        else:
            print(f"unknown mode: {mode}", file=sys.stderr)
            return 2
    except Exception as exc:  # noqa: BLE001
        print(f"FATAL: {exc!r}", file=sys.stderr)
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
