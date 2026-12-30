"""The log of administrative actions (11.2). An event is stored in the transaction of its action."""
from typing import Optional
from uuid import UUID

from api.v2 import db
from api.v2.clock import now
from api.v2.schemas import Session
from sqlalchemy.ext.asyncio import AsyncSession


def record(session: AsyncSession, caller: Session, action: str, subject: UUID | str, detail: Optional[str] = None) -> None:
    session.add(db.AuditEvent(at=now(), user_id=caller.user.id, action=action, subject=str(subject), detail=detail))
