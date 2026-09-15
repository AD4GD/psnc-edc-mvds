"""Pure naming rules: path segments, content type, extension, object key.

No framework and no I/O - every function here is a deterministic mapping, which
is what makes the object-key layout testable without a stack.
"""
import datetime
import mimetypes
import posixpath
import re

import filetype


def sanitize_path_segment(value: str, fallback: str = "default") -> str:
    def normalize_segment(segment: str) -> str:
        segment = segment.strip().lower()
        segment = re.sub(r"[^a-z0-9._-]", "-", segment)
        return segment.strip(".-_")

    normalized = normalize_segment(value)
    if normalized:
        return normalized

    normalized_fallback = normalize_segment(fallback)
    return normalized_fallback or "default"


def resolve_requester_folder(s3_config: dict, requester_hint: str = None) -> str:
    configured_default_folder = s3_config.get("default_folder") or "default"

    if requester_hint:
        return sanitize_path_segment(requester_hint, fallback=configured_default_folder)

    return sanitize_path_segment(configured_default_folder, fallback="default")


def detect_content_type(headers, first_bytes: bytes) -> str:
    """Content type from the provider header, then magic detection on the head.

    Magic detection runs on the first ~8 KiB (`PEEK_BYTES`) that were peeked
    from the stream and are re-attached to it, never on the whole file - that
    is what keeps the pass-through from buffering.
    """
    content_type_header = headers.get("content-type")
    content_type = content_type_header if (content_type_header and content_type_header != "application/octet-stream") else None

    if not content_type:
        kind = filetype.guess(first_bytes)
        content_type = kind.mime if kind else None

    # Fallback to octet-stream, never to JSON. `application/octet-stream` means
    # "bytes of unknown type": an explicit octet-stream header (or a stream that
    # magic detection cannot name) is a binary payload. octet-stream maps to .bin.
    if not content_type:
        content_type = "application/octet-stream"

    return content_type


def extension_for(content_type: str) -> str:
    ext = mimetypes.guess_extension(content_type)
    if ext:
        return ext

    if "json" in content_type:
        return ".json"
    if "csv" in content_type:
        return ".csv"
    if "pdf" in content_type:
        return ".pdf"
    if "html" in content_type:
        return ".html"
    if "xml" in content_type:
        return ".xml"
    if "text" in content_type:
        return ".txt"
    return ".bin"


def build_object_key(
    s3_config: dict,
    asset_id: str,
    requester_folder: str,
    transfer_process_id: str,
    ext: str,
) -> str:
    participant_folder = sanitize_path_segment(
        requester_folder,
        fallback=s3_config.get("default_folder") or "default",
    )
    timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    # Domain-segmented key: {participant}/transfers/{transferProcessId}/{asset}-{ts}{ext}.
    # transferProcessId scopes the object to one tenant+transfer namespace, keeps the
    # key collision-free, ties it to the registry identity, and leaves
    # {participant}/assets/{...} free for a future asset-file upload. The presigned
    # download URL is therefore confined to exactly this key.
    filename = f"{asset_id}-{timestamp}{ext}"
    return posixpath.join(participant_folder, "transfers", transfer_process_id, filename)
