import base64
import hashlib
import hmac
from typing import Optional
from uuid import UUID, uuid4

from api.core.settings import OnboardingSettings, ProjectSettings
from api.exceptions.registration_service_exceptions import RecordNotFoundException, UnauthorizedException
from api.services.clients import keycloak_service
from fastapi import Depends, Header, HTTPException, status


# ----- dependencies / helpers -----
def get_bearer_token(authorization: Optional[str] = Header(None)) -> str:
    """Extract Bearer token from Authorization header or raise 401."""
    if not authorization:
        raise UnauthorizedException(message="Missing Authorization header", action="access protected resource")
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise UnauthorizedException(message="Missing Authorization header", action="access protected resource")
    return parts[1]


def require_dsh_api_key(x_api_key: Optional[str] = Header(None)) -> str:
    """Validate the x-api-key header against the configured DSH_API_KEY.
    If DSH_API_KEY is not configured, the endpoint is publicly accessible."""
    if not ProjectSettings.dsh_api_key:
        return ""
    if not x_api_key:
        raise UnauthorizedException(
            message="Missing x-api-key header", action="access protected resource"
        )
    if not hmac.compare_digest(x_api_key, ProjectSettings.dsh_api_key):
        raise UnauthorizedException(
            message="Invalid API key", action="access protected resource"
        )
    return x_api_key


async def get_current_participant(token: str = Depends(get_bearer_token)):
    """Dependency resolving the participant linked to the authenticated Keycloak user."""
    from api.services.clients import async_postgres_service  # local import to avoid circular import

    try:
        keycloak_service.introspect_token(token)
    except Exception:
        raise UnauthorizedException(message="Invalid or expired token", action="access protected resource")

    keycloak_id = keycloak_service.get_keycloak_id_from_token(token)
    if not keycloak_id:
        raise RecordNotFoundException(
            message="No participant linked to this account. Contact admin.",
            record_type="participant",
            status_code=403,
        )

    participant = await async_postgres_service.get_participant_by_keycloak_id(keycloak_id)
    if not participant:
        raise RecordNotFoundException(message="Participant not found", record_type="participant")
    return participant



async def get_current_or_external_participant(token: str = Depends(get_bearer_token)):
    """Like get_current_participant, but auto-provisions an external participant.

    Used by the VC issuance/listing and self-service connector endpoints: a
    Participants Registry user has no local onboarding, and these are keyed by
    participant_id.
    """
    from api.services.app.participant_service import participant_service  # local import to avoid circular import

    try:
        keycloak_service.introspect_token(token)
    except Exception:
        raise UnauthorizedException(message="Invalid or expired token", action="access protected resource")

    participant = await participant_service.get_or_create_external_participant(token)
    if not participant:
        raise RecordNotFoundException(
            message="No participant linked to this account. Contact admin.",
            record_type="participant",
            status_code=403,
        )
    return participant


async def get_onboarding_participant(token: str = Depends(get_bearer_token)):
    """The participant for the deployment's onboarding mode.

    iSHARE users never go through the local onboarding, so they get a participant on first use.
    """
    if OnboardingSettings.ishare:
        return await get_current_or_external_participant(token)
    return await get_current_participant(token)


def require_ishare_onboarding():
    if not OnboardingSettings.ishare:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")


async def require_admin_token(token: str = Depends(get_bearer_token)):
    """Dependency to require Keycloak admin role (raises 403 on insufficient privileges)."""
    try:
        keycloak_service.require_admin(token)
    except ValueError as exc:
        raise UnauthorizedException(message=str(exc), action="require admin role")
    return token


async def require_admin_or_api_key(authorization: Optional[str] = Header(None), x_api_key: Optional[str] = Header(None)) -> None:
    """Admin bearer token, or - for scripts - the DSH_API_KEY when one is configured. Never public."""
    if x_api_key and ProjectSettings.dsh_api_key and hmac.compare_digest(x_api_key, ProjectSettings.dsh_api_key):
        return
    await require_admin_token(get_bearer_token(authorization))


async def require_admin_or_self(participant_id: UUID, token: str = Depends(get_bearer_token)) -> str:
    """Dependency allowing admins, or the participant whose id is the route's `participant_id` path parameter."""
    try:
        keycloak_service.require_admin(token)
    except ValueError:
        participant = await get_current_participant(token)
        if participant.id != participant_id:
            raise UnauthorizedException(message="Not authorized for this participant", action="access participant")
    return token


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create_did(name: str) -> str:
    return "_".join(name.split()) + "_" + str(uuid4())


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


# async def make_jwt(payload: Dict, key_name: str, verification_method: str) -> str:
#     """
#     Creates a signed JWT (JWS) using Vault for signing.
#     Handles Vault's specific response format and ensures URL-safe Base64 encoding.
#     """
#     # 1. Prepare Header
#     # EdDSA is standard for Ed25519 keys. If using RSA, change to RS256.
#     header = {"alg": "EdDSA", "typ": "JWT", "kid": verification_method}

#     header_b64 = b64url(json.dumps(header, separators=(",", ":")).encode())
#     payload_b64 = b64url(json.dumps(payload, separators=(",", ":")).encode())
#     signing_input = f"{header_b64}.{payload_b64}".encode()

#     vault_response = vault_service.sign_data(key_name, signing_input)
#     # await asyncio.to_thread(
#     #     vault_service.sign_data,
#     #     key_name,
#     #     signing_input
#     #     # hash_algorithm=HashAlgorithmEnum.SHA2_256 # Uncomment if using RSA/EC keys
#     # )

#     # 3. Parse Vault Response (format: "vault:v1:base64_signature")
#     try:
#         # Extract the base64 part after the last colon
#         print(vault_response)
#         sig_base64_std = vault_response.split(":")[-1]
#     except AttributeError:
#         # Fallback if Vault returns raw bytes or unexpected format
#         sig_base64_std = vault_response

#     # 4. Convert Standard Base64 (Vault) -> Raw Bytes -> URL-Safe Base64 (JWT)
#     sig_b64url = b64url(base64.b64decode(sig_base64_std))
#     # sig_b64url = b64url(sig_bytes)
#     print(sig_base64_std)
#     print(sig_b64url)

#     return f"{header_b64}.{payload_b64}.{sig_b64url}"
