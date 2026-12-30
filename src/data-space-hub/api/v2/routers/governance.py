"""What the governing authority decides after the admission: measures, incidents, appointments and recognitions."""
from typing import Optional

from api.core.database import get_db
from api.v2.paging import Paging, paging
from api.v2.schemas import (
    AppealDecision,
    AppealInput,
    Appointment,
    AppointmentEnd,
    AppointmentReview,
    AppointmentStatus,
    BlockedDid,
    ExclusionDecision,
    FirstIssuer,
    Incident,
    IncidentClosure,
    IncidentStatus,
    Measure,
    MeasureType,
    NewAppointment,
    NewBlockedDid,
    NewIncident,
    NewRecognition,
    OptionalReason,
    Page,
    ReasonInput,
    RecognisedDataSpace,
    RecognitionPrerequisites,
    Report,
    Session,
    StatementInput,
    WarningOutcome,
    WorklistItem,
)
from api.v2.services import appointments, first_issuer, incidents, measures, recognitions, reports, trust_list
from api.v2.services.providers import Accounts, Mailer, get_accounts, get_mailer
from api.v2.session import current_session, require_function, require_role
from api.v2.wallets import Wallets, get_wallets
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Governance"])

authority = require_role("governingAuthority")
admission = require_function("admission")
steering = require_function("steering")


# ── Measures (3.7) ────────────────────────────────────────────────


@router.get("/measures", response_model=Page[Measure], summary="The measures the caller may see (3.7)")
async def list_measures(
    page: Paging = Depends(paging),
    participant_id: Optional[str] = Query(None, alias="participantId"),
    measure_type: Optional[MeasureType] = Query(None, alias="type"),
    under_way: Optional[bool] = Query(None, alias="open"),
    appeal_pending: bool = Query(False, alias="appealPending"),
    appealed: bool = False,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[Measure]:
    return await measures.list_measures(
        db,
        caller,
        page,
        participant_id=participant_id,
        measure_type=measure_type,
        under_way=under_way,
        appeal_pending=appeal_pending,
        appealed=appealed,
    )


@router.get("/measures/{measure_id}", response_model=Measure, summary="One measure")
async def get_measure(measure_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)) -> Measure:
    return await measures.get_measure(db, caller, measure_id)


@router.post("/measures/{measure_id}/statements", response_model=Measure, summary="Add a statement to the hearing")
async def add_statement(
    measure_id: str, body: StatementInput, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> Measure:
    return await measures.add_statement(db, caller, measure_id, body.text)


@router.post("/measures/{measure_id}/appeal", response_model=Measure, summary="Appeal against a suspension or an exclusion")
async def file_appeal(
    measure_id: str, body: AppealInput, caller: Session = Depends(require_role("participant", "community")), db: AsyncSession = Depends(get_db)
) -> Measure:
    return await measures.file_appeal(db, caller, measure_id, body.grounds)


@router.post("/measures/{measure_id}/lift", response_model=Measure, summary="Lift a suspension")
async def lift_suspension(
    measure_id: str, body: ReasonInput, caller: Session = Depends(admission), db: AsyncSession = Depends(get_db), mailer: Mailer = Depends(get_mailer)
) -> Measure:
    return await measures.lift(db, caller, measure_id, body.reason, mailer)


@router.post("/measures/{measure_id}/close", response_model=Measure, summary="Close a warning")
async def close_warning(
    measure_id: str, body: WarningOutcome, caller: Session = Depends(admission), db: AsyncSession = Depends(get_db), mailer: Mailer = Depends(get_mailer)
) -> Measure:
    return await measures.close_warning(db, caller, measure_id, body, mailer)


@router.post("/measures/{measure_id}/decision", response_model=Measure, summary="Decide on a proposed exclusion after the hearing")
async def decide_exclusion(
    measure_id: str,
    body: ExclusionDecision,
    caller: Session = Depends(steering),
    db: AsyncSession = Depends(get_db),
    mailer: Mailer = Depends(get_mailer),
) -> Measure:
    return await measures.decide_exclusion(db, caller, measure_id, body, mailer)


@router.post("/measures/{measure_id}/appeal/decision", response_model=Measure, summary="Decide on an appeal")
async def decide_appeal(
    measure_id: str,
    body: AppealDecision,
    caller: Session = Depends(steering),
    db: AsyncSession = Depends(get_db),
    wallets: Wallets = Depends(get_wallets),
    mailer: Mailer = Depends(get_mailer),
) -> Measure:
    return await measures.decide_appeal(db, caller, measure_id, body, wallets, mailer)


# ── Incidents (5.1) ───────────────────────────────────────────────


@router.get("/incidents", response_model=Page[Incident], summary="The incidents the caller may see (5.1)")
async def list_incidents(
    page: Paging = Depends(paging),
    participant_id: Optional[str] = Query(None, alias="participantId"),
    status: Optional[IncidentStatus] = None,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[Incident]:
    return await incidents.list_incidents(db, caller, page, participant_id, status)


@router.post("/incidents", response_model=Incident, summary="Report a security incident")
async def report_incident(
    body: NewIncident, caller: Session = Depends(require_role("participant", "community")), db: AsyncSession = Depends(get_db)
) -> Incident:
    return await incidents.report(db, caller, body)


@router.post("/incidents/{incident_id}/closure", response_model=Incident, summary="Close an incident with a written report")
async def close_incident(
    incident_id: str, body: IncidentClosure, caller: Session = Depends(authority), db: AsyncSession = Depends(get_db)
) -> Incident:
    return await incidents.close(db, caller, incident_id, body.report)


# ── Appointments (1.3) ────────────────────────────────────────────


@router.get("/appointments", response_model=Page[Appointment], summary="The appointments the caller may see (1.3)")
async def list_appointments(
    page: Paging = Depends(paging),
    participant_id: Optional[str] = Query(None, alias="participantId"),
    status: Optional[AppointmentStatus] = None,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[Appointment]:
    return await appointments.list_appointments(db, caller, page, participant_id, status)


@router.post("/appointments", response_model=Appointment, summary="Appoint a participant to a role")
async def create_appointment(body: NewAppointment, caller: Session = Depends(steering), db: AsyncSession = Depends(get_db)) -> Appointment:
    return await appointments.appoint(db, caller, body)


@router.post("/appointments/first-issuer", response_model=Appointment, summary="Admit and appoint the first issuer of the data space (1.2, 9.2)")
async def appoint_first_issuer(
    body: FirstIssuer,
    caller: Session = Depends(steering),
    db: AsyncSession = Depends(get_db),
    accounts: Accounts = Depends(get_accounts),
    mailer: Mailer = Depends(get_mailer),
    wallets: Wallets = Depends(get_wallets),
) -> Appointment:
    return await first_issuer.appoint(db, caller, body, accounts, mailer, wallets)


@router.post("/appointments/{appointment_id}/review", response_model=Appointment, summary="Record a periodic review (4.2)")
async def review_appointment(
    appointment_id: str, body: AppointmentReview, caller: Session = Depends(steering), db: AsyncSession = Depends(get_db)
) -> Appointment:
    return await appointments.review(db, caller, appointment_id, body.note)


@router.post("/appointments/{appointment_id}/end", response_model=Appointment, summary="Suspend or end an appointment")
async def end_appointment(
    appointment_id: str, body: AppointmentEnd, caller: Session = Depends(steering), db: AsyncSession = Depends(get_db)
) -> Appointment:
    return await appointments.end(db, caller, appointment_id, body)


@router.post("/appointments/{appointment_id}/relinquishment", response_model=Appointment, summary="Give up a role while staying a member (3.6)")
async def relinquish_appointment(
    appointment_id: str, body: OptionalReason, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> Appointment:
    return await appointments.relinquish(db, caller, appointment_id, body.reason)


# ── Block list and recognised data spaces (7) ─────────────────────


@router.post("/block-list", response_model=BlockedDid, summary="Block a member of a recognised data space (7.3)")
async def add_blocked_did(body: NewBlockedDid, caller: Session = Depends(steering), db: AsyncSession = Depends(get_db)) -> BlockedDid:
    return await trust_list.block(db, caller, body)


@router.delete("/block-list/{entry_id}", status_code=204, response_class=Response, summary="Remove a DID from the block list")
async def remove_blocked_did(entry_id: str, caller: Session = Depends(steering), db: AsyncSession = Depends(get_db)) -> None:
    await trust_list.unblock(db, caller, entry_id)


@router.get(
    "/recognised-data-spaces", response_model=list[RecognisedDataSpace], summary="Recognised data spaces (7.2)", dependencies=[Depends(authority)]
)
async def list_recognised_data_spaces(db: AsyncSession = Depends(get_db)) -> list[RecognisedDataSpace]:
    return await recognitions.list_all(db)


@router.post("/recognised-data-spaces", response_model=RecognisedDataSpace, summary="Prepare the recognition of a data space")
async def create_recognition(body: NewRecognition, caller: Session = Depends(steering), db: AsyncSession = Depends(get_db)) -> RecognisedDataSpace:
    return await recognitions.create(db, caller, body)


@router.put(
    "/recognised-data-spaces/{recognition_id}/prerequisites",
    response_model=RecognisedDataSpace,
    summary="Record what has been verified before the recognition",
)
async def update_prerequisites(
    recognition_id: str, body: RecognitionPrerequisites, caller: Session = Depends(steering), db: AsyncSession = Depends(get_db)
) -> RecognisedDataSpace:
    return await recognitions.record_prerequisites(db, caller, recognition_id, body)


@router.post(
    "/recognised-data-spaces/{recognition_id}/activation",
    response_model=RecognisedDataSpace,
    summary="Bring a recognition into effect",
)
async def activate_recognition(recognition_id: str, caller: Session = Depends(steering), db: AsyncSession = Depends(get_db)) -> RecognisedDataSpace:
    return await recognitions.activate(db, caller, recognition_id)


@router.post("/recognised-data-spaces/{recognition_id}/end", response_model=RecognisedDataSpace, summary="End a recognition")
async def end_recognition(
    recognition_id: str, body: ReasonInput, caller: Session = Depends(steering), db: AsyncSession = Depends(get_db)
) -> RecognisedDataSpace:
    return await recognitions.end(db, caller, recognition_id, body.reason)


# ── Report and worklist (5.3) ─────────────────────────────────────


@router.get("/reports/current", response_model=Report, summary="The figures of the periodic report (5.3)", dependencies=[Depends(authority)])
async def get_report(db: AsyncSession = Depends(get_db)) -> Report:
    return await reports.current_report(db)


@router.get("/worklist", response_model=list[WorklistItem], summary="What awaits the governing authority", dependencies=[Depends(authority)])
async def get_worklist(db: AsyncSession = Depends(get_db)) -> list[WorklistItem]:
    return await reports.worklist(db)
