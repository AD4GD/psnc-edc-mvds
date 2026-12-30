from typing import Literal, Optional
from urllib.parse import quote
from uuid import UUID

from api.core.database import get_db
from api.v2.paging import Paging, paging
from api.v2.schemas import (
    AdmissionCheckId,
    AgreementInput,
    Application,
    ApplicationReceipt,
    CheckInput,
    EmailConfirmation,
    EmailConfirmed,
    NewApplication,
    OnboardingStage,
    Page,
    RegistryLookupInput,
    RegistryLookupResult,
    RequestDecision,
    Session,
)
from api.v2.services import applications, setup
from api.v2.services.hosting import Hosting, get_hosting
from api.v2.services.providers import Accounts, Mailer, RegistryProvider, get_accounts, get_mailer, get_registry
from api.v2.session import current_session, require_function, require_role
from api.v2.wallets import Wallets, get_wallets
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Onboarding"])


@router.post("/applications", status_code=201, response_model=ApplicationReceipt, summary="Apply for admission (3.2)")
async def submit_application(
    body: NewApplication, db: AsyncSession = Depends(get_db), mailer: Mailer = Depends(get_mailer)
) -> ApplicationReceipt:
    return await applications.submit(db, body, mailer)


@router.post("/applications/email-confirmations", response_model=EmailConfirmed, summary="Confirm the contact email address; creates the account")
async def confirm_email(
    body: EmailConfirmation,
    db: AsyncSession = Depends(get_db),
    accounts: Accounts = Depends(get_accounts),
    mailer: Mailer = Depends(get_mailer),
) -> EmailConfirmed:
    return await applications.confirm_email(db, body.token, accounts, mailer)


@router.get("/applications", response_model=Page[Application], summary="The applications the caller may see")
async def list_applications(
    page: Paging = Depends(paging),
    stage: Optional[list[OnboardingStage]] = Query(None),
    source: Optional[Literal["portal", "community"]] = None,
    community_id: Optional[str] = Query(None, alias="communityId"),
    q: Optional[str] = None,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[Application]:
    return await applications.list_applications(db, caller, page, stage, source, community_id, q)


@router.get("/applications/{application_id}", response_model=Application, summary="One application")
async def get_application(application_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)) -> Application:
    return await applications.get_application(db, caller, application_id)


@router.post("/applications/{application_id}/agreement", response_model=Application, summary="Accept the accession agreement (3.2, 8.1)")
async def accept_agreement(
    application_id: str, body: AgreementInput, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> Application:
    return await applications.accept_agreement(db, caller, application_id, body)


@router.get(
    "/applications/{application_id}/agreement/signed-copy", response_class=Response, summary="The signed agreement that the applicant uploaded (8.1)"
)
async def get_signed_copy(application_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)) -> Response:
    document = await applications.signed_copy(db, caller, application_id)
    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(document.file_name, safe='')}",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    }
    return Response(document.content, media_type="application/pdf", headers=headers)


@router.put("/applications/{application_id}/checks/{check_id}", response_model=Application, summary="Record an admission check (3.3)")
async def record_check(
    application_id: str,
    check_id: AdmissionCheckId,
    body: CheckInput,
    caller: Session = Depends(require_role("issuer")),
    db: AsyncSession = Depends(get_db),
) -> Application:
    return await applications.record_check(db, caller, application_id, check_id, body)


@router.post("/registry-lookups", response_model=RegistryLookupResult, summary="Look an identifier up in its register (3.3)")
async def lookup_registry(
    body: RegistryLookupInput,
    caller: Session = Depends(require_role("issuer")),
    db: AsyncSession = Depends(get_db),
    registry: RegistryProvider = Depends(get_registry),
) -> RegistryLookupResult:
    return await applications.lookup_registry(db, caller, body, registry)


@router.post("/applications/{application_id}/decision", response_model=Application, summary="Admit or reject an applicant (3.3)")
async def decide(
    application_id: str,
    body: RequestDecision,
    caller: Session = Depends(require_function("admission")),
    db: AsyncSession = Depends(get_db),
    accounts: Accounts = Depends(get_accounts),
    hosting: Hosting = Depends(get_hosting),
    mailer: Mailer = Depends(get_mailer),
    wallets: Wallets = Depends(get_wallets),
) -> Application:
    decided = await applications.decide(db, caller, application_id, body, accounts, mailer)
    if decided.source.kind != "community" or decided.stage != "setup":
        return decided
    await setup.set_up_member(db, UUID(decided.id), hosting, mailer, wallets)
    return await applications.get_application(db, caller, application_id)
