from typing import Optional

from api.core.database import get_db
from api.v2.did import DidResolver, get_did_resolver
from api.v2.paging import Paging, paging
from api.v2.schemas import (
    ChangeRequest,
    ConformanceResult,
    ConnectorEndpoints,
    Contact,
    DidChallenge,
    DidChangeInput,
    Measure,
    MechanismInput,
    NewMeasure,
    Page,
    Participant,
    ParticipantStatus,
    RegisteredDataChangeInput,
    RequestDecision,
    RequestStatus,
    Session,
    WithdrawalInput,
)
from api.v2.services import access, measures, participants
from api.v2.services.conformance import ConformanceTester, get_conformance_tester
from api.v2.services.providers import Mailer, get_mailer
from api.v2.session import current_session, require_role
from api.v2.wallets import Wallets, get_wallets
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Participants"])


@router.get("/participants", response_model=Page[Participant], summary="The participants the caller may see")
async def list_participants(
    page: Paging = Depends(paging),
    status: Optional[list[ParticipantStatus]] = Query(None),
    member_of: Optional[str] = Query(None, alias="memberOf"),
    q: Optional[str] = None,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[Participant]:
    return await participants.list_participants(db, caller, page, status, member_of, q)


@router.get("/participants/{participant_id}", response_model=Participant, summary="One participant")
async def get_participant(participant_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)) -> Participant:
    return await participants.get_participant(db, caller, participant_id)


@router.patch("/participants/{participant_id}/contact", response_model=Participant, summary="Change the contact person (3.5)")
async def update_contact(
    participant_id: str, body: Contact, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> Participant:
    return await participants.update_contact(db, caller, participant_id, body)


@router.put("/participants/{participant_id}/connector", response_model=Participant, summary="Change the endpoints of an own connector (3.5)")
async def update_connector(
    participant_id: str, body: ConnectorEndpoints, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> Participant:
    return await participants.update_connector(db, caller, participant_id, body)


@router.post("/participants/{participant_id}/conformance-tests", response_model=ConformanceResult, summary="Repeat the conformance test (4.2)")
async def run_conformance_test(
    participant_id: str,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
    tester: ConformanceTester = Depends(get_conformance_tester),
) -> ConformanceResult:
    return await participants.run_conformance_test(db, caller, participant_id, tester)


@router.put(
    "/participants/{participant_id}/access-mechanism", response_model=Participant, summary="How the provider's decisions on access take effect (P28)"
)
async def set_access_mechanism(
    participant_id: str, body: MechanismInput, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> Participant:
    return await access.set_mechanism(db, caller, participant_id, body.mechanism)


@router.post("/participants/{participant_id}/measures", response_model=Measure, summary="Warn, suspend or propose to exclude a participant (3.7)")
async def create_measure(
    participant_id: str,
    body: NewMeasure,
    caller: Session = Depends(require_role("governingAuthority")),
    db: AsyncSession = Depends(get_db),
    mailer: Mailer = Depends(get_mailer),
) -> Measure:
    return await measures.create(db, caller, participant_id, body, mailer)


@router.post("/participants/{participant_id}/withdrawal", response_model=Participant, summary="Leave the data space after the notice period (3.6)")
async def request_withdrawal(
    participant_id: str, body: WithdrawalInput, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> Participant:
    return await participants.request_withdrawal(db, caller, participant_id, body)


@router.delete("/participants/{participant_id}/withdrawal", response_model=Participant, summary="Stay in the data space after all")
async def cancel_withdrawal(participant_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)) -> Participant:
    return await participants.cancel_withdrawal(db, caller, participant_id)


@router.post(
    "/participants/{participant_id}/did-challenge", response_model=DidChallenge, summary="A challenge to sign with a key of the new DID (3.2, 3.5)"
)
async def create_did_challenge(
    participant_id: str, body: DidChangeInput, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> DidChallenge:
    return await participants.create_did_challenge(db, caller, participant_id, body.did)


@router.post("/participants/{participant_id}/change-requests", response_model=ChangeRequest, summary="Ask to change the registered data (3.5)")
async def request_change(
    participant_id: str,
    body: RegisteredDataChangeInput,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
    resolver: DidResolver = Depends(get_did_resolver),
) -> ChangeRequest:
    return await participants.request_change(db, caller, participant_id, body, resolver)


@router.get("/change-requests", response_model=Page[ChangeRequest], summary="Changes of registered data")
async def list_change_requests(
    page: Paging = Depends(paging),
    participant_id: Optional[str] = Query(None, alias="participantId"),
    status: Optional[RequestStatus] = None,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[ChangeRequest]:
    return await participants.list_changes(db, caller, page, participant_id, status)


@router.delete("/change-requests/{change_id}", status_code=204, response_class=Response, summary="Withdraw a pending change")
async def withdraw_change(change_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)) -> None:
    await participants.withdraw_change(db, caller, change_id)


@router.post("/change-requests/{change_id}/decision", response_model=ChangeRequest, summary="Decide on a change; the credential is reissued (10.4)")
async def decide_change(
    change_id: str,
    body: RequestDecision,
    caller: Session = Depends(require_role("issuer")),
    db: AsyncSession = Depends(get_db),
    resolver: DidResolver = Depends(get_did_resolver),
    wallets: Wallets = Depends(get_wallets),
    mailer: Mailer = Depends(get_mailer),
) -> ChangeRequest:
    return await participants.decide_change(db, caller, change_id, body, resolver, wallets, mailer)
