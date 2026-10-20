"""Pure naming rules: path segments, content type, extension, object key."""
import codecs
import datetime
import json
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


def detect_content_type(headers, first_bytes: bytes, complete: bool = False) -> str:
    """Content type from the provider header, else detection on `first_bytes`.

    Detection sees only the peeked head (the whole body when `complete`), never the
    whole file - that is what keeps the pass-through from buffering.
    """
    content_type_header = headers.get("content-type")
    content_type = content_type_header if (content_type_header and content_type_header != "application/octet-stream") else None

    if not content_type:
        kind = filetype.guess(first_bytes)
        content_type = kind.mime if kind else None

    # Magic numbers only name binary formats; JSON and other text are told apart here.
    if not content_type:
        content_type = text_content_type(first_bytes, complete)

    # Never fall back to JSON: unnameable bytes are a binary payload, and a wrong
    # .json extension follows the object all the way to the user.
    if not content_type:
        content_type = "application/octet-stream"

    return content_type


def text_content_type(head: bytes, complete: bool):
    """application/json or text/plain when `head` is UTF-8 text, None for binary."""
    try:
        # final=False: a multi-byte character cut off at the end of the head is not an error
        text = codecs.getincrementaldecoder("utf-8-sig")().decode(head, final=False)
    except UnicodeDecodeError:
        return None
    stripped = text.lstrip()
    if not stripped or "\x00" in text:
        return None
    # A truncated head cannot be parsed, so only a complete body has to be valid JSON.
    if stripped[0] in "{[" and (not complete or _is_json(text)):
        return "application/json"
    return "text/plain"


def _is_json(text: str) -> bool:
    try:
        json.loads(text)
    except ValueError:
        return False
    return True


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
    # {participant}/transfers/{transferProcessId}/{asset}-{ts}{ext} - the id keeps the
    # key collision-free and leaves {participant}/assets/... free for other uploads.
    filename = f"{asset_id}-{timestamp}{ext}"
    return posixpath.join(participant_folder, "transfers", transfer_process_id, filename)
