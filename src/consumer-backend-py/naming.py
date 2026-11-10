"""Pure naming rules: path segments, content type, extension, object key."""
import codecs
import datetime
import json
import mimetypes
import posixpath
import re
from typing import Optional, Tuple
from urllib.parse import urlparse

import filetype

# Where mimetypes (the image's /etc/mime.types) and the dashboard's mime package differ - an unusual
# pick such as ".xsl" for XML, or a type one of them lacks. The dashboard's fileExtensionFor holds the
# same list.
PREFERRED_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/tiff": ".tif",
    "application/xml": ".xml",
    "application/x-netcdf": ".nc",
    "application/vnd.apache.parquet": ".parquet",
    "application/x-hdf5": ".h5",
    "application/x-bzip2": ".bz2",
    "audio/mpeg": ".mp3",
}

# Types that say nothing about the payload, so the file is named from other clues.
GENERIC_MEDIA_TYPES = {
    "application/octet-stream",
    "binary/octet-stream",
    "application/unknown",
    "application/download",
    "application/force-download",
    "application/x-download",
}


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


def resolve_file_type(
    declared_type: Optional[str],
    response_type: Optional[str],
    first_bytes: bytes,
    url: Optional[str],
    complete: bool,
) -> Tuple[str, str]:
    """(content type, extension) of a payload, in the order of README "File Type Handling".

    Detection sees only the peeked head, never the whole file - that is what keeps
    the pass-through from buffering.
    """
    text = _as_text(first_bytes, complete)
    for value in (declared_type, response_type):
        media_type, ext = _describe(value)
        if ext and _fits(media_type, text, complete):
            return (value.strip() if "/" in value else media_type or "application/octet-stream"), ext

    ext = _url_extension(url)
    if ext:
        return mimetypes.guess_type(f"file{ext}")[0] or "application/octet-stream", ext

    kind = filetype.guess(first_bytes)
    if kind:
        return kind.mime, f".{kind.extension}"

    if text and text.strip():
        return ("application/json", ".json") if _looks_like_json(text, complete) else ("text/plain", ".txt")

    return "application/octet-stream", ".bin"


def _describe(value: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """(media type, extension) of a declared or served type. A bare "MMZX" or ".png" typed into
    the asset editor has an extension, and a media type when mimetypes knows it."""
    token = (value or "").split(";")[0].strip().lower()
    if not token or token in GENERIC_MEDIA_TYPES:
        return None, None
    if "/" not in token:
        name = token.lstrip(".")
        return (mimetypes.guess_type(f"file.{name}")[0], f".{name}") if _is_extension_token(name) else (None, None)
    ext = PREFERRED_EXTENSIONS.get(token) or mimetypes.guess_extension(token)
    if not ext:
        # unregistered, e.g. application/x-mmzx or application/gpx+xml: name the file after the subtype
        name = token.split("/", 1)[1].removeprefix("x-").split("+", 1)[0]
        ext = f".{name}" if _is_extension_token(name) else None
    return token, ext


def _fits(media_type: Optional[str], text: Optional[str], complete: bool) -> bool:
    """A JSON type needs content that looks like JSON, any other text type UTF-8 text."""
    media_type = media_type or ""
    subtype = media_type.rsplit("/", 1)[-1]
    if subtype == "json" or subtype.endswith("+json"):
        return text is not None and _looks_like_json(text, complete)
    if media_type.startswith("text/") or subtype == "xml" or subtype.endswith("+xml"):
        return text is not None
    return True


def _url_extension(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    stem, _, ext = posixpath.basename(urlparse(url).path).rpartition(".")
    ext = ext.lower()
    return f".{ext}" if stem and _is_extension_token(ext) else None


def _is_extension_token(value: str) -> bool:
    return re.fullmatch(r"[a-z0-9]{1,10}", value) is not None and re.search(r"[a-z]", value) is not None


def _as_text(head: bytes, complete: bool) -> Optional[str]:
    try:
        # final=False: a multi-byte character cut off at the end of the head is not an error
        text = codecs.getincrementaldecoder("utf-8")().decode(head, final=complete)
    except UnicodeDecodeError:
        return None
    return None if "\x00" in text else text.removeprefix("\ufeff")


def _looks_like_json(text: str, complete: bool) -> bool:
    # A truncated head cannot be parsed, so only a complete file has to be valid JSON.
    if not text.lstrip().startswith(("{", "[")):
        return False
    if not complete:
        return True
    try:
        json.loads(text)
        return True
    except ValueError:
        return False


def build_object_key(
    s3_config: dict,
    asset_id: str,
    requester_folder: str,
    transfer_process_id: str,
    ext: str,
    name: Optional[str] = None,
) -> str:
    participant_folder = sanitize_path_segment(
        requester_folder,
        fallback=s3_config.get("default_folder") or "default",
    )
    timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    # {participant}/transfers/{transferProcessId}/{asset}-{ts}{ext} - the id keeps the
    # key collision-free and leaves {participant}/assets/... free for other uploads.
    filename = f"{name}{ext}" if name else f"{asset_id}-{timestamp}{ext}"
    return posixpath.join(participant_folder, "transfers", transfer_process_id, filename)
