from typing import Optional

from api.core.database import get_db
from api.v2.paging import Paging, paging
from api.v2.schemas import (
    CommunityInterfaceInfo,
    CommunityMember,
    CommunityRegistration,
    CommunityRegistrationResult,
    CommunitySummary,
    OptionalReason,
    Page,
    Session,
)
from api.v2.services import communities
from api.v2.session import current_session
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/communities/{community_id}", tags=["Communities"])


@router.get("/members", response_model=Page[CommunityMember], summary="The members registered through the community (3.4)")
async def list_members(
    community_id: str,
    page: Paging = Depends(paging),
    q: Optional[str] = None,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[CommunityMember]:
    return await communities.list_members(db, caller, community_id, page, q)


@router.get("/summary", response_model=CommunitySummary, summary="Counts of the registered members")
async def get_summary(community_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)) -> CommunitySummary:
    return await communities.summary(db, caller, community_id)


@router.get("/interface", response_model=CommunityInterfaceInfo, summary="What the community's platform needs to register members")
async def get_interface(
    community_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> CommunityInterfaceInfo:
    return await communities.interface(db, caller, community_id)


@router.post("/members/{participant_id}/departure", response_model=CommunityMember, summary="Report that a member left the community")
async def report_departure(
    community_id: str, participant_id: str, body: OptionalReason, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> CommunityMember:
    return await communities.report_departure(db, caller, community_id, participant_id, body.reason)


@router.post("/registrations", response_model=CommunityRegistrationResult, summary="Submit a member's application and signed agreement")
async def submit_registration(
    community_id: str, body: CommunityRegistration, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> CommunityRegistrationResult:
    return await communities.register(db, caller, community_id, body)


@router.get("/registrations/{registration_id}", response_model=CommunityRegistrationResult, summary="The state of a registration")
async def get_registration(
    community_id: str, registration_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> CommunityRegistrationResult:
    return await communities.get_registration(db, caller, community_id, registration_id)
