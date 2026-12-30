"""Appointed roles in effect (core 1.3): active and not past their end."""
from typing import Optional
from uuid import UUID

from api.v2 import db
from api.v2.clock import now
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def in_effect(role: str, participant_id: Optional[UUID] = None):
    held = select(db.Appointment).where(db.Appointment.role == role, db.Appointment.status == "active", db.Appointment.valid_until > now())
    if participant_id:
        held = held.where(db.Appointment.participant_id == participant_id)
    return held.order_by(db.Appointment.appointed_at, db.Appointment.id)


async def holds(session: AsyncSession, participant_id: UUID, role: str) -> bool:
    return (await session.scalars(in_effect(role, participant_id).limit(1))).unique().first() is not None


async def issuer_was_appointed(session: AsyncSession) -> bool:
    return await session.scalar(select(db.Appointment.id).where(db.Appointment.role == "issuer").limit(1)) is not None
