from typing import Optional

from api.core.database import get_db
from api.v2.paging import Paging, paging
from api.v2.profile import accession_agreement, profile
from api.v2.schemas import (
    AccessionAgreement,
    DataSpaceProfile,
    DirectoryEntry,
    DirectorySummary,
    EntityType,
    OperatorEntry,
    Page,
    TrustedIssuerList,
)
from api.v2.services import directory
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Public"])


@router.get("/profile", response_model=DataSpaceProfile, summary="The data space's profile (14.1, Annex B)")
async def get_profile() -> DataSpaceProfile:
    return profile()


@router.get("/accession-agreement", response_model=AccessionAgreement, summary="The accession agreement in force (8.1)")
async def get_accession_agreement() -> AccessionAgreement:
    return accession_agreement()


@router.get("/operators", response_model=list[OperatorEntry], summary="The operators of the shared services (11.2)")
async def list_operators(db: AsyncSession = Depends(get_db)) -> list[OperatorEntry]:
    return await directory.list_operators(db)


@router.get("/directory", response_model=Page[DirectoryEntry], summary="The participant directory (11.1)")
async def list_directory(
    page: Paging = Depends(paging),
    q: Optional[str] = None,
    country: Optional[str] = None,
    entity_type: Optional[EntityType] = Query(None, alias="entityType"),
    db: AsyncSession = Depends(get_db),
) -> Page[DirectoryEntry]:
    return await directory.list_directory(db, page, q, country, entity_type)


@router.get("/directory-summary", response_model=DirectorySummary, summary="Counts and countries of the listed participants")
async def get_directory_summary(db: AsyncSession = Depends(get_db)) -> DirectorySummary:
    return await directory.directory_summary(db)


@router.get("/directory/{participant_id}", response_model=DirectoryEntry, summary="One entry of the participant directory")
async def get_directory_entry(participant_id: str, db: AsyncSession = Depends(get_db)) -> DirectoryEntry:
    return await directory.get_directory_entry(db, participant_id)


@router.get("/trusted-issuers", response_model=TrustedIssuerList, summary="The published trusted issuer list with its block list (9.3, 7.3)")
async def get_trusted_issuers(db: AsyncSession = Depends(get_db)) -> TrustedIssuerList:
    return await directory.published_trusted_issuer_list(db)
