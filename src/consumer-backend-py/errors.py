"""Pump exceptions. Deliberately not `HTTPException`: the pump runs in a background
worker, so a status code raised here would never reach a client.
"""


class UploadAborted(Exception):
    """Raised while reading from the provider when the upload already failed."""


class TruncationDetected(Exception):
    """An upload that ended cleanly does not match a re-fetch of the same URL.

    A source killed mid-stream ends with a clean EOF and no exception, so without
    this the truncated object would be stored as complete.
    """


class ConfigurationError(Exception):
    """Missing S3 endpoint, credentials, or an EDR without endpoint/token.

    Repeats identically on every attempt, so the pump does not retry it.
    """


def safe_error(exc: BaseException) -> str:
    """Human-readable error for the status endpoint.

    Never includes anything from `dataAddress`; a type plus a short message is enough to branch on.
    """
    text = str(exc)
    if len(text) > 500:
        text = text[:500]
    return f"{type(exc).__name__}: {text}"
