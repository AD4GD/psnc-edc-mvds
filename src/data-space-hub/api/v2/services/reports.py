"""The figures of the periodic report (core 5.3) and the governing authority's worklist."""
from datetime import timedelta

from api.v2 import db
from api.v2.clock import now
from api.v2.schemas import Report, WorklistItem
from api.v2.services.applications import UNDECIDED
from sqlalchemy import func, null, select
from sqlalchemy.ext.asyncio import AsyncSession

CURRENT = ("active", "suspended", "withdrawing")
REVIEW_HORIZON = timedelta(days=60)


async def current_report(session: AsyncSession) -> Report:
    async def count(table, *conditions) -> int:
        return await session.scalar(select(func.count()).select_from(table).where(*conditions)) or 0

    current = db.Participant.status.in_(CURRENT)
    pending = db.Application.stage.in_(UNDECIDED)
    unexpired = db.Credential.valid_until > now()
    return Report(
        generated_at=now(),
        participants=await count(db.Participant, current),
        natural_persons=await count(db.Participant, current, db.Participant.entity_type == "naturalPerson"),
        admissions=await count(db.Decision, db.Decision.outcome == "approved"),
        rejections=await count(db.Decision, db.Decision.outcome == "rejected"),
        suspensions=await count(db.Measure, db.Measure.type == "suspension"),
        exclusions=await count(db.Measure, db.Measure.type == "exclusion", db.Measure.state == "excluded"),
        withdrawals=await count(db.Participant, db.Participant.status == "withdrawn"),
        incidents=await count(db.Incident),
        pending_applications=await count(db.Application, pending),
        overdue_applications=await count(db.Application, pending, db.Application.decision_due_at <= now()),
        credentials_valid=await count(db.Credential, db.Credential.status == "valid", unexpired),
        credentials_suspended=await count(db.Credential, db.Credential.status == "suspended", unexpired),
    )


async def worklist(session: AsyncSession) -> list[WorklistItem]:
    application, measure, appointment = db.Application, db.Measure, db.Appointment
    under_review = appointment.status == "active", appointment.next_review_at <= now() + REVIEW_HORIZON
    kinds = {
        "applicationsAwaitingDecision": (application.decision_due_at, application.stage == "decision"),
        "applicationsInVerification": (application.decision_due_at, application.stage == "verification"),
        "openWarnings": (measure.remedy_until, measure.type == "warning", measure.state == "open"),
        "suspensions": (None, measure.type == "suspension", measure.state == "open"),
        "exclusionHearings": (None, measure.type == "exclusion", measure.state == "hearing"),
        "pendingAppeals": (measure.appeal_filed_at, measure.appeal_filed_at.is_not(None), measure.appeal_outcome.is_(None)),
        "openIncidents": (None, db.Incident.status == "reported"),
        "appointmentReviews": (appointment.next_review_at, *under_review),
    }
    items = []
    for kind, (date, *conditions) in kinds.items():
        earliest = null() if date is None else func.min(date)
        count, following = (await session.execute(select(func.count(), earliest).where(*conditions))).one()
        if count:
            items.append(WorklistItem(kind=kind, count=count, next=following))
    return items
