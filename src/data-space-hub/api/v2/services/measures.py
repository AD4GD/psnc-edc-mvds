"""Warnings, suspensions and exclusions with their hearings and appeals (core 3.7)."""
from datetime import timedelta
from typing import Optional
from uuid import UUID

from api.core.logging_config import setup_logging
from api.v2 import db
from api.v2.clock import now
from api.v2.errors import conflict, forbidden, invalid, not_found
from api.v2.ids import parse_id
from api.v2.paging import Paging, fetch_page
from api.v2.profile import profile
from api.v2.schemas import (
    Appeal,
    AppealDecision,
    ExclusionDecision,
    Measure,
    NewExclusion,
    NewMeasure,
    NewSuspension,
    NewWarning,
    Page,
    Session,
    Statement,
    WarningOutcome,
)
from api.v2.services import delivery, issuing, lifecycle, notices, participants
from api.v2.services.providers import Mailer
from api.v2.session import assert_function
from api.v2.wallets import Wallets
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = setup_logging()

UNDER_WAY = ("open", "hearing")
EXCLUSION = "Exclusion of the participant (3.7)."


def to_api(m: db.Measure) -> Measure:
    return Measure(
        id=str(m.id),
        participant_id=str(m.participant_id),
        participant_name=m.participant.legal_name,
        type=m.type,
        state=m.state,
        breach=m.breach,
        created_at=m.created_at,
        created_by=m.created_by,
        notified_at=m.notified_at,
        decided_by=m.decided_by,
        remedy_until=m.remedy_until,
        emergency=m.emergency,
        appeal_due_by=m.appeal_due_by,
        statements=[Statement(by=s.by, author=s.author, text=s.text, at=s.at) for s in m.statements],
        appeal=(
            Appeal(grounds=m.appeal_grounds, filed_at=m.appeal_filed_at, outcome=m.appeal_outcome, reason=m.appeal_reason, decided_at=m.appeal_decided_at)
            if m.appeal_filed_at
            else None
        ),
        closed_at=m.closed_at,
        outcome=m.outcome,
    )


def _authority_name(caller: Session) -> str:
    return "Steering function" if "steering" in caller.functions else "Admission function"


# ── Reading ───────────────────────────────────────────────────────


async def list_measures(
    session: AsyncSession,
    caller: Session,
    page: Paging,
    *,
    participant_id: Optional[str] = None,
    measure_type: Optional[str] = None,
    under_way: Optional[bool] = None,
    appeal_pending: bool = False,
    appealed: bool = False,
) -> Page[Measure]:
    statement = select(db.Measure)
    if not caller.has_role("governingAuthority"):
        statement = statement.where(participants.acting_for(caller, db.Measure))
    if participant_id:
        statement = statement.where(db.Measure.participant_id == parse_id(participant_id))
    if measure_type:
        statement = statement.where(db.Measure.type == measure_type)
    if under_way is not None:
        statement = statement.where(db.Measure.state.in_(UNDER_WAY) if under_way else db.Measure.state.not_in(UNDER_WAY))
    pending = db.Measure.appeal_filed_at.is_not(None) & db.Measure.appeal_outcome.is_(None)
    order = [db.Measure.created_at.desc(), db.Measure.id]
    if appeal_pending:
        statement = statement.where(pending)
    if appealed:
        statement = statement.where(db.Measure.appeal_filed_at.is_not(None))
        order.insert(0, case((pending, 0), else_=1))
    rows, total = await fetch_page(session, statement.order_by(*order), page)
    return Page[Measure](items=[to_api(m) for m in rows], total=total)


async def _visible(session: AsyncSession, caller: Session, measure_id: str, *, for_update: bool = False) -> db.Measure:
    pid = parse_id(measure_id)
    statement = select(db.Measure).where(db.Measure.id == pid).execution_options(populate_existing=True)
    found = pid and (await session.scalars(statement.with_for_update() if for_update else statement)).first()
    if not found:
        raise not_found("Measure not found.")
    if not caller.has_role("governingAuthority") and not participants.acts_for(caller, found.participant):
        raise forbidden("You may not see this measure.")
    return found


async def get_measure(session: AsyncSession, caller: Session, measure_id: str) -> Measure:
    return to_api(await _visible(session, caller, measure_id))


async def _saved(session: AsyncSession, caller: Session, measure: db.Measure) -> Measure:
    measure_id = str(measure.id)
    await session.commit()
    return to_api(await _visible(session, caller, measure_id))


# ── Warning and suspension ────────────────────────────────────────


async def create(session: AsyncSession, caller: Session, participant_id: str, body: NewMeasure, mailer: Mailer) -> Measure:
    function = "steering" if isinstance(body, NewExclusion) else "admission"
    assert_function(caller, function)
    participant = await lifecycle.load_participant(session, participant_id, for_update=True)
    if participant.status not in ("active", "suspended", "withdrawing"):
        raise conflict("status", "Measures apply to participants only.")
    if not body.breach.strip():
        raise invalid("Describe the breach.")
    same = select(db.Measure.id).where(
        db.Measure.participant_id == participant.id, db.Measure.type == body.type, db.Measure.state.in_(UNDER_WAY)
    )
    if await session.scalar(same.limit(1)):
        raise conflict("duplicate", f"{'An' if body.type == 'exclusion' else 'A'} {body.type} is already in effect.")
    timing = profile().timing
    measure = db.Measure(
        participant_id=participant.id,
        type=body.type,
        state="hearing" if isinstance(body, NewExclusion) else "open",
        breach=body.breach,
        created_at=now(),
        created_by=f"{function.capitalize()} function",
        created_by_user_id=caller.user.id,
        decided_by=function,
        statements=[],
    )
    if isinstance(body, NewWarning):
        period = timing.remedy_period.value
        # Periods end on a calendar day in UTC.
        if body.remedy_until.astimezone(now().tzinfo).date() < (now() + timedelta(days=period)).date():
            raise invalid(f"The remedy period is at least {period} days (3.7).", code="remedyPeriod")
        measure.remedy_until = body.remedy_until
    if isinstance(body, NewSuspension):
        measure.emergency = body.emergency
        measure.appeal_due_by = now() + timedelta(days=timing.appeal_period.value)
        suspended = await lifecycle.suspend_all(session, participant.id)
        ended = await lifecycle.revoke_grants_of(session, participant.id)
        if participant.status != "withdrawing":
            participant.status = "suspended"
        await lifecycle.publish(session, [*suspended, *ended])
    session.add(measure)
    await session.flush()
    logger.info(f"Measure {measure.id} ({body.type}) against {participant.id}, taken by {caller.user.id}")
    measure_id = str(measure.id)
    await session.commit()
    await notify(session, measure.id, mailer)
    return to_api(await _visible(session, caller, measure_id))


async def notify(session: AsyncSession, measure_id: UUID, mailer: Mailer) -> None:
    """The hearing before an exclusion starts with the notice, so api.v2.services.maintenance repeats one that failed."""
    statement = select(db.Measure).where(db.Measure.id == measure_id).with_for_update().execution_options(populate_existing=True)
    measure = (await session.scalars(statement)).one()
    if not measure.notified_at and measure.state in UNDER_WAY and await notices.measure_taken(mailer, measure):
        measure.notified_at = now()
    await session.commit()


async def close_warning(session: AsyncSession, caller: Session, measure_id: str, body: WarningOutcome, mailer: Mailer) -> Measure:
    measure = await _visible(session, caller, measure_id, for_update=True)
    if measure.type != "warning" or measure.state != "open":
        raise conflict("state", "Only an open warning can be closed.")
    default = "Remedied." if body.outcome == "remedied" else "Not remedied within the remedy period."
    _close(measure, caller, body.outcome, body.reason or default)
    return await _closed(session, caller, measure, mailer)


async def _closed(session: AsyncSession, caller: Session, measure: db.Measure, mailer: Mailer) -> Measure:
    saved = await _saved(session, caller, measure)
    await notices.measure_closed(mailer, measure)
    return saved


def _close(measure: db.Measure, caller: Session, state: str, outcome: str) -> None:
    measure.state = state
    measure.outcome = outcome
    measure.closed_at = now()
    measure.closed_by_user_id = caller.user.id


async def lift(session: AsyncSession, caller: Session, measure_id: str, reason: str, mailer: Mailer) -> Measure:
    measure = await _visible(session, caller, measure_id, for_update=True)
    if measure.type != "suspension" or measure.state != "open":
        raise conflict("state", "Only a suspension in effect can be lifted.")
    await _lift(session, caller, measure, reason.strip() or "Suspension lifted.")
    return await _closed(session, caller, measure, mailer)


async def _lift(session: AsyncSession, caller: Session, measure: db.Measure, outcome: str) -> None:
    """The delegations and access authorizations stay revoked, as revocation is permanent (10.6)."""
    participant = await lifecycle.load_participant(session, measure.participant_id, for_update=True)
    _close(measure, caller, "lifted", outcome)
    if participant.status == "suspended":
        participant.status = "active"
    await lifecycle.publish(session, await lifecycle.reinstate_all(session, participant.id))


# ── Hearing and exclusion ─────────────────────────────────────────


async def add_statement(session: AsyncSession, caller: Session, measure_id: str, text: str) -> Measure:
    measure = await _visible(session, caller, measure_id, for_update=True)
    if not text.strip():
        raise invalid("The statement is empty.")
    if measure.state not in UNDER_WAY:
        raise conflict("closed", "The measure is closed.")
    authority = caller.has_role("governingAuthority")
    measure.statements.append(
        db.Statement(
            by="governingAuthority" if authority else "participant",
            author=_authority_name(caller) if authority else caller.user.name,
            author_user_id=caller.user.id,
            text=text,
            at=now(),
        )
    )
    return await _saved(session, caller, measure)


async def decide_exclusion(session: AsyncSession, caller: Session, measure_id: str, body: ExclusionDecision, mailer: Mailer) -> Measure:
    measure = await _visible(session, caller, measure_id, for_update=True)
    if measure.type != "exclusion" or measure.state != "hearing":
        raise conflict("state", "Only a proposed exclusion can be decided.")
    if not body.reason.strip():
        raise invalid("State the reason for the decision.", code="reasonRequired")
    timing = profile().timing
    hearing = timing.remedy_period.value
    had_time = measure.notified_at is not None and measure.notified_at + timedelta(days=hearing) <= now()
    if not had_time and not any(s.by == "participant" for s in measure.statements):
        raise conflict(
            "notHeard", f"The participant must be heard before an exclusion (3.7): wait for its statement or {hearing} days from the notice to it."
        )
    if not body.exclude:
        _close(measure, caller, "notExcluded", body.reason)
        return await _closed(session, caller, measure, mailer)

    participant = await lifecycle.load_participant(session, measure.participant_id, for_update=True)
    _close(measure, caller, "excluded", body.reason)
    measure.appeal_due_by = now() + timedelta(days=timing.appeal_period.value)
    others = select(db.Measure).where(db.Measure.participant_id == participant.id, db.Measure.id != measure.id, db.Measure.state == "open")
    for other in (await session.scalars(others)).all():
        _close(other, caller, "lifted" if other.type == "suspension" else "escalated", "Superseded by the exclusion.")
    await lifecycle.publish(session, await lifecycle.end_participation(session, participant, "excluded", EXCLUSION))
    logger.info(f"Participant {participant.id} excluded by {caller.user.id}")
    return await _closed(session, caller, measure, mailer)


# ── Appeal ────────────────────────────────────────────────────────


async def file_appeal(session: AsyncSession, caller: Session, measure_id: str, grounds: str) -> Measure:
    measure = await _visible(session, caller, measure_id, for_update=True)
    if not participants.acts_for(caller, measure.participant):
        raise forbidden("Only the participant concerned can appeal.")
    if (measure.type, measure.state) not in (("suspension", "open"), ("suspension", "lifted"), ("exclusion", "excluded")):
        raise conflict("notAppealable", "Only a suspension or an exclusion can be appealed (3.7).")
    if measure.appeal_filed_at:
        raise conflict("duplicate", "An appeal has already been filed.")
    if not measure.appeal_due_by or measure.appeal_due_by <= now():
        raise conflict("late", "The appeal period has ended (3.7).")
    if not grounds.strip():
        raise invalid("State the grounds of the appeal.")
    measure.appeal_grounds = grounds
    measure.appeal_filed_at = now()
    return await _saved(session, caller, measure)


async def decide_appeal(
    session: AsyncSession, caller: Session, measure_id: str, body: AppealDecision, wallets: Wallets, mailer: Mailer
) -> Measure:
    measure = await _visible(session, caller, measure_id, for_update=True)
    if not measure.appeal_filed_at or measure.appeal_outcome:
        raise conflict("state", "There is no pending appeal.")
    if not body.reason.strip():
        raise invalid("State the reason for the decision.", code="reasonRequired")
    measure.appeal_outcome = body.outcome
    measure.appeal_reason = body.reason
    measure.appeal_decided_at = now()
    measure.appeal_decided_by_user_id = caller.user.id
    credential_id = None
    if body.outcome == "upheld" and measure.type == "suspension" and measure.state == "open":
        await _lift(session, caller, measure, f"Lifted on appeal: {body.reason}")
    if body.outcome == "upheld" and measure.type == "exclusion":
        credential_id = await _readmit(session, measure.participant_id)
        measure.outcome = f"Exclusion reversed on appeal: {body.reason}"
    decided = await _saved(session, caller, measure)
    if credential_id:
        await delivery.deliver(session, credential_id, wallets)
    await notices.appeal_decided(mailer, measure)
    return decided


async def _readmit(session: AsyncSession, participant_id: UUID) -> UUID:
    """Revocation is permanent (10.6), so the participant receives a new credential. Its appointments and grants stay ended."""
    participant = await lifecycle.load_participant(session, participant_id, for_update=True)
    await lifecycle.assert_did_free(session, participant.did, participant.id)
    participant.status = "active"
    participant.listed_since = now()
    participant.withdrawal_requested_at = participant.withdrawal_effective_at = participant.withdrawal_reason = None
    with issuing.refused_out_of_scope(issuing.MEMBERSHIP):
        credential = await issuing.issue_membership(session, participant, application_id=participant.application_id)
    return credential.id
