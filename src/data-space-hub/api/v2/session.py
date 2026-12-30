"""Who calls API v2: the Keycloak bearer token, introspected, turned into the portal's Session.

The realm roles and user attributes are set up by deployment/scripts/keycloak/configure_dataspace.py.
"""
import asyncio
from typing import Optional

from api.core.database import get_db
from api.core.logging_config import setup_logging
from api.services.clients import keycloak_service
from api.v2 import db as tables
from api.v2.errors import ApiError, forbidden, unauthenticated
from api.v2.ids import parse_id
from api.v2.profile import profile
from api.v2.schemas import ActorRole, GovernanceFunction, Session, SessionUser
from api.v2.services import roles as appointed
from api.v2.services.lifecycle import LEFT
from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = setup_logging()

ROLES: dict[str, ActorRole] = {
    "applicant": "applicant",
    "participant": "participant",
    "community": "community",
    "issuer": "issuer",
    "governing-authority": "governingAuthority",
}
FUNCTIONS: dict[str, GovernanceFunction] = {
    "steering-function": "steering",
    "admission-function": "admission",
    "technical-function": "technical",
}
ID_CLAIMS = ("application_id", "participant_id", "community_id", "issuer_id")


def session_from_claims(claims: dict) -> Session:
    realm_roles = set((claims.get("realm_access") or {}).get("roles") or [])
    ids = {claim: claims.get(claim) or None for claim in ID_CLAIMS}
    return Session(
        user=SessionUser(
            id=claims.get("sub") or "",
            name=claims.get("name") or claims.get("preferred_username") or "",
            email=claims.get("email") or "",
        ),
        roles=[role for name, role in ROLES.items() if name in realm_roles],
        functions=[fn for name, fn in FUNCTIONS.items() if name in realm_roles],
        **ids,
    )


def _bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthenticated()
    return token.strip()


async def optional_session(authorization: Optional[str] = Header(None)) -> Optional[Session]:
    token = _bearer(authorization)
    if token is None:
        return None
    try:
        claims = await asyncio.to_thread(keycloak_service.introspect_token, token)
    except ValueError:
        raise unauthenticated("Your session has expired. Sign in again.")
    except Exception:
        raise ApiError(503, "unavailable", "The sign-in service cannot be reached. Try again later.")
    return session_from_claims(claims)


async def _acts_as_community(db: AsyncSession, participant_id: Optional[str]) -> bool:
    """A community registers members only while it is appointed, and acts for the registered ones until they leave (3.4, 3.5)."""
    pid = parse_id(participant_id or "")
    status = pid and await db.scalar(select(tables.Participant.status).where(tables.Participant.id == pid))
    if not status or status in LEFT:
        return False
    if profile().community_registration.enabled and await appointed.holds(db, pid, "communityRegistration"):
        return True
    member = select(tables.Participant.id).where(tables.Participant.member_of_id == pid, tables.Participant.status.not_in(LEFT))
    return await db.scalar(member.limit(1)) is not None


async def _operates_issuer(db: AsyncSession, issuer_id: Optional[str]) -> bool:
    pid = parse_id(issuer_id or "")
    return pid is not None and await appointed.holds(db, pid, "issuer")


async def with_recorded_roles(db: AsyncSession, session: Session) -> Session:
    """An applicant becomes a participant with its activation. The roles of a community and of an issuer
    follow the governing authority's appointments, whatever the token says."""
    roles, community_id = list(session.roles), session.community_id
    pid = parse_id(session.participant_id or "")
    if pid:
        status = await db.scalar(select(tables.Participant.status).where(tables.Participant.id == pid))
        if status and status != "onboarding":
            roles = [*(r for r in roles if r not in ("applicant", "participant")), "participant"]
    if "participant" in roles and "community" not in roles:
        community_id = session.participant_id
        if await _acts_as_community(db, community_id):
            roles.append("community")
    elif "community" in roles and not await _acts_as_community(db, community_id):
        roles.remove("community")
    if "issuer" in roles and not await _operates_issuer(db, session.issuer_id):
        roles.remove("issuer")
    return session.model_copy(update={"roles": roles, "community_id": community_id if "community" in roles else None})


async def current_session(session: Optional[Session] = Depends(optional_session), db: AsyncSession = Depends(get_db)) -> Session:
    if session is None:
        raise unauthenticated()
    if session.participant_id or session.has_role("community", "issuer"):
        return await with_recorded_roles(db, session)
    return session


def require_role(*roles: ActorRole):
    async def dependency(session: Session = Depends(current_session)) -> Session:
        if not session.has_role(*roles):
            raise forbidden("This action is not available for your role.")
        return session

    return dependency


def assert_function(session: Session, function: GovernanceFunction) -> None:
    if function not in session.functions:
        raise forbidden(f"Only the {function} function of the governing authority may do this (2.2).", code="wrongFunction")


def require_function(function: GovernanceFunction):
    async def dependency(session: Session = Depends(require_role("governingAuthority"))) -> Session:
        assert_function(session, function)
        return session

    return dependency
