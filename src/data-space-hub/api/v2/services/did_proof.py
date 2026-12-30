"""Proof that an organisation controls a DID (3.2): it signs the hub's challenge with a key of the DID document."""
import secrets
from datetime import timedelta
from typing import Optional

from api.core.settings import ProjectSettings
from api.v2 import db
from api.v2 import did as dids
from api.v2.clock import now
from api.v2.errors import conflict, invalid
from api.v2.schemas import DidChallenge

MINUTES = 10

Challenge = db.DidChallenge | db.DidChangeChallenge


def new_challenge(did: str) -> dict:
    return {"did": did, "challenge": secrets.token_urlsafe(32), "expires_at": now() + timedelta(minutes=MINUTES)}


def to_api(challenge: Challenge) -> DidChallenge:
    return DidChallenge(did=challenge.did, challenge=challenge.challenge, audience=ProjectSettings.issuer_did, expires_at=challenge.expires_at)


def assert_current(challenge: Optional[Challenge]) -> None:
    if not challenge:
        raise conflict("noChallenge", "Request a challenge first.")
    if challenge.expires_at <= now():
        raise conflict("expired", "The challenge has expired. Request a new one.")


def _check_claims(payload: dict, challenge: Challenge) -> None:
    audience = payload.get("aud")
    if payload.get("iss") != challenge.did:
        raise dids.InvalidJws(f"The payload must name {challenge.did} in iss.")
    if ProjectSettings.issuer_did not in (audience if isinstance(audience, list) else [audience]):
        raise dids.InvalidJws(f"The payload must name {ProjectSettings.issuer_did} in aud.")
    nonce = payload.get("nonce")
    if not isinstance(nonce, str) or not secrets.compare_digest(nonce.encode(), challenge.challenge.encode()):
        raise dids.InvalidJws("The payload must repeat the challenge in nonce.")
    expiry = payload.get("exp")
    if expiry is not None and (not isinstance(expiry, (int, float)) or expiry <= now().timestamp()):
        raise dids.InvalidJws("The proof has expired.")


async def verify(compact: str, challenge: Challenge, resolver: dids.DidResolver) -> None:
    try:
        jws = dids.Jws.parse(compact)
        _check_claims(jws.payload, challenge)
        dids.verify_signed_by(jws, challenge.did, await resolver.resolve(challenge.did))
    except (dids.InvalidJws, dids.DidError) as e:
        raise invalid(str(e), code="invalidProof")
