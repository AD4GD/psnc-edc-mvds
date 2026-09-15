"""Storage configuration, client construction and object-level operations.

Framework-free on purpose: nothing here knows about FastAPI, so the same
functions serve the HTTP routes and the background pump. Configuration problems
surface as `ConfigurationError`; the route layer is what turns one into a 500.
"""
import logging
import os
from typing import Optional

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from config import DOWNLOAD_URL_TTL_SECONDS, env_bool
from errors import ConfigurationError, safe_error

logger = logging.getLogger(__name__)


def get_storage_credentials():
    return {
        "endpoint": os.environ.get("STORAGE_ENDPOINT"),
        "access_key": os.environ.get("STORAGE_ACCESS_KEY"),
        "secret_key": os.environ.get("STORAGE_SECRET_KEY"),
        "is_secure": os.environ.get("STORAGE_IS_SECURE"),
    }


def get_s3_config():
    endpoint_url = os.environ.get("S3_ENDPOINT_URL")

    # Backward-compatible: accept STORAGE_ENDPOINT with or without scheme.
    if not endpoint_url:
        storage_data = get_storage_credentials()
        endpoint = (storage_data.get("endpoint") or "").strip() if storage_data else ""
        is_secure = env_bool(storage_data.get("is_secure"), default=False)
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


def make_s3_client(s3_config: dict):
    """boto3 client for the configured endpoint, signing with SigV4."""
    return boto3.client(
        "s3",
        endpoint_url=s3_config["endpoint_url"],
        aws_access_key_id=s3_config["access_key"],
        aws_secret_access_key=s3_config["secret_key"],
        region_name=s3_config["region"],
        config=Config(signature_version="s3v4"),
    )


def require_complete_config(s3_config: dict) -> None:
    """Fail before the first byte when the deployment cannot store anything."""
    if not s3_config["endpoint_url"]:
        raise ConfigurationError("S3 endpoint is not configured (S3_ENDPOINT_URL or STORAGE_ENDPOINT)")
    if not s3_config["access_key"] or not s3_config["secret_key"]:
        raise ConfigurationError(
            "S3 credentials are not configured (S3_ACCESS_KEY/S3_SECRET_KEY or STORAGE_ACCESS_KEY/STORAGE_SECRET_KEY)"
        )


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
        logger.info("Bucket '%s' created successfully.", bucket_name)
    except ClientError as exc:
        error_code = (exc.response.get("Error") or {}).get("Code")
        if error_code in {"BucketAlreadyOwnedByYou", "BucketAlreadyExists"}:
            return
        raise


def presign_get(object_key: str) -> str:
    """Presigned GET for one object, signed against the storage endpoint.

    The host in the signature comes from the same `S3_ENDPOINT_URL` the backend
    uploads through - which must therefore be the browser-reachable URL (e.g.
    http://storage.localhost via traefik, or the public storage host in a real
    deployment), not an internal container name. Signing is pure computation
    (no network I/O); the signature covers exactly `object_key`, so it cannot be
    widened to a tenant or bucket prefix.
    """
    s3_config = get_s3_config()
    if not s3_config["endpoint_url"]:
        raise ConfigurationError("S3 endpoint is not configured")
    client = make_s3_client(s3_config)
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": s3_config["bucket"], "Key": object_key},
        ExpiresIn=DOWNLOAD_URL_TTL_SECONDS,
    )


def delete_object_best_effort(s3_client, bucket: str, object_key: Optional[str]) -> None:
    """Remove the object a failed attempt may have left behind.

    A hard error mid-upload already makes s3transfer abort the in-flight
    multipart, so there is nothing at `object_key` - the delete is a no-op.
    A silent truncation (clean EOF, no exception) instead *completes* the
    multipart and leaves a truncated object, and that is exactly what must not
    survive to the next attempt. Delete is idempotent, so calling it on every
    failure is safe and covers both cases.
    """
    if not object_key:
        return
    try:
        s3_client.delete_object(Bucket=bucket, Key=object_key)
        logger.info("Removed object from failed attempt: %s", object_key)
    except Exception as exc:  # noqa: BLE001 - cleanup must never mask the real error
        logger.warning("Could not delete stale object %s: %s", object_key, safe_error(exc))
