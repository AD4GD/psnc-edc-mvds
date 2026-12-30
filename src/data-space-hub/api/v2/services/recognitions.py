"""Recognised data spaces (core 7.2). An active recognition adds its issuers to the draft of the trusted issuer list."""
from api.v2 import db
from api.v2 import did as dids
from api.v2.clock import now
from api.v2.errors import conflict, invalid, not_found
from api.v2.ids import parse_id
from api.v2.schemas import NewRecognition, RecognisedDataSpace, RecognitionPrerequisites, Session
from api.v2.services import audit
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def to_api(r: db.Recognition) -> RecognisedDataSpace:
    return RecognisedDataSpace(
        id=str(r.id),
        name=r.name,
        data_space_id=r.data_space_id,
        governing_authority=r.governing_authority,
        issuers=r.issuers,
        mutual=r.mutual,
        notice_hours=r.notice_hours,
        prerequisites=r.prerequisites,
        valid_until=r.valid_until,
        status=r.status,
        activated_at=r.activated_at,
        ended_at=r.ended_at,
        ended_reason=r.ended_reason,
    )


async def list_all(session: AsyncSession) -> list[RecognisedDataSpace]:
    return [to_api(r) for r in await session.scalars(select(db.Recognition).order_by(db.Recognition.created_at, db.Recognition.id))]


async def _load(session: AsyncSession, recognition_id: str) -> db.Recognition:
    pid = parse_id(recognition_id)
    found = pid and (await session.scalars(select(db.Recognition).where(db.Recognition.id == pid).with_for_update())).first()
    if not found:
        raise not_found("Recognition not found.")
    return found


async def create(session: AsyncSession, caller: Session, body: NewRecognition) -> RecognisedDataSpace:
    if not body.name.strip() or not body.issuers or not all(dids.method(i.did) for i in body.issuers):
        raise invalid("Name the data space and at least one issuer DID.")
    if body.valid_until <= now():
        raise invalid("The recognition must end in the future.")
    recognition = db.Recognition(
        name=body.name,
        data_space_id=body.data_space_id,
        governing_authority=body.governing_authority,
        issuers=[i.model_dump(mode="json", by_alias=True) for i in body.issuers],
        mutual=body.mutual,
        notice_hours=body.notice_hours,
        prerequisites=body.prerequisites.model_dump(mode="json", by_alias=True),
        valid_until=body.valid_until,
        status="inPreparation",
        created_by_user_id=caller.user.id,
    )
    session.add(recognition)
    await session.flush()
    audit.record(session, caller, "recognition.prepared", recognition.id, body.name)
    await session.commit()
    return to_api(recognition)


async def record_prerequisites(
    session: AsyncSession, caller: Session, recognition_id: str, body: RecognitionPrerequisites
) -> RecognisedDataSpace:
    recognition = await _load(session, recognition_id)
    if recognition.status != "inPreparation":
        raise conflict("status", "Prerequisites are recorded before the recognition takes effect.")
    recognition.prerequisites = body.model_dump(mode="json", by_alias=True)
    audit.record(session, caller, "recognition.prerequisites", recognition.id, body.model_dump_json(by_alias=True))
    await session.commit()
    return to_api(recognition)


async def activate(session: AsyncSession, caller: Session, recognition_id: str) -> RecognisedDataSpace:
    recognition = await _load(session, recognition_id)
    if recognition.status != "inPreparation":
        raise conflict("status", "The recognition is not in preparation.")
    met = RecognitionPrerequisites.model_validate(recognition.prerequisites)
    if not (met.checks_equivalent and met.standard_versions and met.did_methods and met.conformance_tested_with):
        raise conflict(
            "prerequisites", "Equivalent checks, standard versions, DID methods and a conformance test with a member are required first (7.2)."
        )
    recognition.status = "active"
    recognition.activated_at = now()
    audit.record(session, caller, "recognition.activated", recognition.id)
    await session.commit()
    return to_api(recognition)


async def end(session: AsyncSession, caller: Session, recognition_id: str, reason: str) -> RecognisedDataSpace:
    recognition = await _load(session, recognition_id)
    if recognition.status == "ended":
        raise conflict("status", "The recognition has already ended.")
    if not reason.strip():
        raise invalid("State the reason.", code="reasonRequired")
    recognition.status = "ended"
    recognition.ended_at = now()
    recognition.ended_reason = reason
    audit.record(session, caller, "recognition.ended", recognition.id, reason)
    await session.commit()
    return to_api(recognition)
