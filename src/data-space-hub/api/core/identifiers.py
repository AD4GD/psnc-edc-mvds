"""Helpers for deriving EDC Identity Hub identifiers.

The Identity Hub ``participantContextId`` is an arbitrary, caller-chosen string
(it is the participant context's primary key and the raw segment in API paths,
e.g. ``/v1alpha/participants/{participantContextId}/credentials``). It does NOT
have to be a GUID and has no technical relationship to the DID - EDC's own
super-user context uses the plain string ``super-user``.

To avoid making participants invent and track a separate GUID, we default the
participant context id to the last path segment of their ``did:web`` (the
human-readable name they already chose). It is URL-path-safe, known to the
participant, and derivable - no base64, no hand-generated GUID.
"""

from urllib.parse import unquote


def derive_participant_context_id(did: str) -> str:
    """Return the participant context id derived from a ``did:web``.

    The last ``:``-separated segment of the DID, URL-decoded. Per the did:web
    spec, the host/port colon is percent-encoded (``%3A``), so real colons only
    separate segments - the last segment is the participant identifier.

    Examples::

        did:web:virtual-ih%3A7113:testuser -> "testuser"
        did:web:consumer-ih%3A7083:alice   -> "alice"
        did:web:example.com                -> "example.com"
    """
    if not did:
        return ""
    segment = did.rstrip(":").split(":")[-1]
    return unquote(segment)
