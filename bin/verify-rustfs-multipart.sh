#!/bin/bash
# S0 spike (DEM-697): verify RustFS multipart upload, abort cleanup and presigned Range GET.
#
# One command: starts a throwaway RustFS container (compose/spike-rustfs.yaml),
# runs the checks, restarts the container to prove aborted-part trash is purged,
# then tears the container down.
#
#   bin/verify-rustfs-multipart.sh                              # run checks and tear down
#   KEEP=1 bin/verify-rustfs-multipart.sh                       # leave the container running
#   RUSTFS_IMAGE_TAG=1.0.0-rc.2 bin/verify-rustfs-multipart.sh  # check another RustFS version
#   PYTHON=/usr/bin/python3 bin/verify-rustfs-multipart.sh      # pick the interpreter
#
# Re-run this after any RustFS version bump: it is the cheapest way to tell whether
# multipart, abort cleanup and ranged presigned GET still behave.
#
# Exit code 0 when every check passes.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

PROJECT="rustfs-spike"
CONTAINER="${PROJECT}-storage-1"
ENDPOINT="http://127.0.0.1:9000"
COMPOSE_FILE="${ROOT_DIR}/compose/spike-rustfs.yaml"
SPIKE_PY="${SCRIPT_DIR}/verify-rustfs-multipart.py"
RESULT_FILE="$(mktemp)"
IMAGE_TAG="${RUSTFS_IMAGE_TAG:-1.0.0-alpha.85}"
export RUSTFS_IMAGE_TAG="${IMAGE_TAG}"

# Interpreter: PYTHON env override, then the repo venv if it exists, then python3.
# The venv is untracked, so a fresh clone must still work.
PY="${PYTHON:-}"
if [ -z "${PY}" ]; then
  if [ -x "${ROOT_DIR}/venv/bin/python" ]; then
    PY="${ROOT_DIR}/venv/bin/python"
  else
    PY="python3"
  fi
fi
if ! command -v "${PY}" >/dev/null 2>&1 && [ ! -x "${PY}" ]; then
  echo "[spike] ERROR: python interpreter '${PY}' not found. Set PYTHON=/path/to/python." >&2
  exit 1
fi
if ! "${PY}" -c 'import boto3, requests' >/dev/null 2>&1; then
  echo "[spike] ERROR: '${PY}' is missing boto3 and/or requests." >&2
  echo "[spike]        Install them (pip install boto3 requests) or point PYTHON= at an" >&2
  echo "[spike]        interpreter that has them." >&2
  exit 1
fi

export RUSTFS_SPIKE_CONTAINER="${CONTAINER}"
export RUSTFS_ENDPOINT="${ENDPOINT}"
export RUSTFS_ACCESS_KEY="rustfs-admin"
export RUSTFS_SECRET_KEY="rustfs"
export RUSTFS_RESULT_FILE="${RESULT_FILE}"

compose() {
  docker compose --project-name "${PROJECT}" -f "${COMPOSE_FILE}" "$@"
}

wait_for_s3() {
  echo "[spike] waiting for RustFS S3 at ${ENDPOINT} ..."
  for _ in $(seq 1 60); do
    if "${PY}" -c 'import sys,boto3; from botocore.client import Config; c=boto3.client("s3",endpoint_url=sys.argv[1],aws_access_key_id="rustfs-admin",aws_secret_access_key="rustfs",region_name="us-east-1",config=Config(signature_version="s3v4")); c.list_buckets(); ' "${ENDPOINT}" >/dev/null 2>&1; then
      echo "[spike] S3 is ready"
      return 0
    fi
    sleep 1
  done
  echo "[spike] ERROR: S3 did not become ready" >&2
  return 1
}

cleanup() {
  if [ "${KEEP:-0}" != "1" ]; then
    echo "[spike] tearing down storage container"
    compose down -v >/dev/null 2>&1 || true
  else
    echo "[spike] KEEP=1: leaving container running"
  fi
  rm -f "${RESULT_FILE}"
}
trap cleanup EXIT

echo "[spike] starting RustFS storage (${COMPOSE_FILE}), image tag ${IMAGE_TAG}"
compose up -d storage
wait_for_s3

echo "[spike] running verification checks"
"${PY}" "${SPIKE_PY}" verify
verify_rc=$?

TRASH_AFTER_ABORT=""
if [ -s "${RESULT_FILE}" ]; then
  TRASH_AFTER_ABORT="$(sed -n 's/.*"trash_after_abort": \([0-9][0-9]*\).*/\1/p' "${RESULT_FILE}" | tail -1)"
fi

post_rc=0
if [ "${verify_rc}" -eq 0 ]; then
  echo "[spike] restarting container to check trash purge"
  compose restart storage
  wait_for_s3
  if [ -n "${TRASH_AFTER_ABORT}" ]; then
    export RUSTFS_TRASH_AFTER_ABORT="${TRASH_AFTER_ABORT}"
  fi
  "${PY}" "${SPIKE_PY}" post-restart
  post_rc=$?
fi

echo "===================================================================="
if [ "${verify_rc}" -eq 0 ] && [ "${post_rc}" -eq 0 ]; then
  echo "S0 SPIKE: ALL CHECKS PASSED (rustfs ${IMAGE_TAG})"
else
  echo "S0 SPIKE: SOME CHECKS FAILED (rustfs ${IMAGE_TAG}, verify=${verify_rc} post-restart=${post_rc})"
fi
echo "===================================================================="
exit $(( verify_rc || post_rc ))
