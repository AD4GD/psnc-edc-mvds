"""Rows for the database tests, written directly where API v2 has no endpoint yet."""
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID, uuid4

from api.v2 import db
from api.v2.services import issuing
from sqlalchemy.ext.asyncio import AsyncSession

T0 = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)


async def participant(
    session: AsyncSession,
    name: str,
    *,
    status: str = "active",
    listed: bool = True,
    country: str = "PL",
    entity_type: str = "legalEntity",
    member_of: Optional[db.Participant] = None,
    did: Optional[str] = None,
    id: Optional[UUID] = None,
) -> db.Participant:
    slug = name.lower().replace(" ", "-")
    p = db.Participant(
        id=id or uuid4(),
        did=did or f"did:web:{slug}.example",
        entity_type=entity_type,
        legal_name=name,
        identifier_type="vat",
        identifier_value=f"PL{abs(hash(name)) % 10**10:010d}",
        country=country,
        contact={"name": "Contact", "email": f"contact@{slug}.example"},
        assurance_level="basic",
        public_administration=False,
        status=status,
        member_of_id=member_of.id if member_of else None,
        dsp_endpoint=f"https://{slug}.example/api/dsp",
        admitted_at=T0,
        listed_since=T0 if listed else None,
    )
    session.add(p)
    await session.commit()
    return p


async def member(session: AsyncSession, name: str, **values) -> db.Participant:
    """A participant with a valid MembershipCredential. The hub's keys must be available (fixture `space`)."""
    p = await participant(session, name, **values)
    await issuing.issue_membership(session, p)
    await session.commit()
    return p


async def appointment(
    session: AsyncSession, holder: db.Participant, role: str, *, status: str = "active", scope: Optional[dict] = None, days: int = 0
) -> db.Appointment:
    a = db.Appointment(
        participant_id=holder.id,
        role=role,
        scope=scope or {},
        appointed_at=T0 + timedelta(days=days),
        valid_until=T0 + timedelta(days=730),
        next_review_at=T0 + timedelta(days=365),
        baseline_verified=True,
        role_requirements_verified=True,
        status=status,
    )
    session.add(a)
    await session.commit()
    return a
