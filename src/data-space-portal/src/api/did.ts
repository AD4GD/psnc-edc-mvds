// Identity Hub identifier helpers (mirrors the hub backend's
// api/core/identifiers.py). The participantContextId is an arbitrary
// caller-chosen string; we default it to the last path segment of the did:web
// so it stays human-readable, URL-path-safe, and known to the participant
// without a separate hand-generated GUID.

/**
 * Derives the participant context id from a did:web - the last ":"-separated
 * segment, URL-decoded. Per the did:web spec the host/port colon is
 * percent-encoded (%3A), so real colons only separate segments.
 *
 *   did:web:virtual-ih%3A7113:testuser -> "testuser"
 *   did:web:consumer-ih%3A7083:alice   -> "alice"
 */
export function deriveParticipantContextId(did: string): string {
  if (!did) return "";
  const segment = did.replace(/:+$/, "").split(":").pop() ?? "";
  try {
    return decodeURIComponent(segment);
  } catch {
    return segment;
  }
}

/**
 * True only when `did` is a complete did:web that carries a participant path
 * segment beyond the domain (e.g. did:web:host%3Aport:name -> 4+ segments).
 * Used to avoid auto-deriving a context id from a half-typed DID.
 */
export function isCompleteDidWeb(did: string): boolean {
  const trimmed = did.trim().replace(/:+$/, "");
  if (!trimmed.startsWith("did:web:")) return false;
  const segments = trimmed.split(":");
  return segments.length >= 4 && segments.every((s) => s.length > 0);
}
