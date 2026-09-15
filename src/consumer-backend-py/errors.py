"""Domain exceptions raised by the transfer pump, plus the error sanitiser.

These are deliberately *not* `HTTPException`: the pump runs in a background
worker, long after the HTTP callback was answered with 202, so a status code
would never reach a client. It would only end up stringified into a task's
`error.message`.
"""


class UploadAborted(Exception):
    """Raised while reading from the provider when the upload already failed."""


class TruncationDetected(Exception):
    """The payload differs between the upload pass and the verification pass.

    Raised when a "clean" upload turns out not to match a re-fetch of the
    same URL - the silent-truncation scenario (a source killed mid-stream, or a
    connector restart, ends with a clean EOF and no exception; httpx cannot see
    the break and the object would otherwise be stored as complete).
    """


class ConfigurationError(Exception):
    """The deployment or the callback payload cannot produce a usable transfer.

    A missing S3 endpoint, absent credentials, or an EDR without endpoint/token:
    conditions that repeat identically on every attempt, so the pump treats them
    as non-retryable and fails the task immediately.
    """


def safe_error(exc: BaseException) -> str:
    """Human-readable error for the status endpoint.

    Never includes anything from `dataAddress`; a type plus a short message is enough to branch on.
    """
    text = str(exc)
    if len(text) > 500:
        text = text[:500]
    return f"{type(exc).__name__}: {text}"
