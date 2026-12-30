from typing import Optional

from api.core.database import get_db
from api.v2.paging import Paging, paging
from api.v2.schemas import (
    Credential,
    CredentialStatus,
    NewExternalIssuer,
    Page,
    ReasonInput,
    ReinstatementInput,
    RenewalInput,
    Session,
    StatusList,
    SuspensionInput,
    TrustedIssuerDraft,
    TrustedIssuerList,
)
from api.v2.services import credentials, status_lists, trust_list
from api.v2.services.conformance import ConformanceTester, get_conformance_tester
from api.v2.services.providers import RegistryProvider, get_registry
from api.v2.session import current_session, require_function, require_role
from api.v2.wallets import Wallets, get_wallets
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["Credentials"])

# The governing authority issues credentials too, the first being that of the issuer (1.2).
manager = require_role("issuer", "governingAuthority")

VC_JWT = "application/vc+jwt"


# ── Credentials ───────────────────────────────────────────────────


@router.get("/credentials", response_model=Page[Credential], summary="The credentials the caller may see (10)")
async def list_credentials(
    page: Paging = Depends(paging),
    holder_id: Optional[str] = Query(None, alias="holderId"),
    issuer_id: Optional[str] = Query(None, alias="issuerId"),
    status: Optional[list[CredentialStatus]] = Query(None),
    credential_type: Optional[str] = Query(None, alias="type"),
    renewal_due: bool = Query(False, alias="renewalDue"),
    q: Optional[str] = None,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
) -> Page[Credential]:
    return await credentials.list_credentials(
        db, caller, page, holder_id=holder_id, issuer_id=issuer_id, statuses=status, credential_type=credential_type, only_due=renewal_due, q=q
    )


@router.get("/credentials/{credential_id}", response_model=Credential, summary="One credential")
async def get_credential(credential_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)) -> Credential:
    return await credentials.get_credential(db, caller, credential_id)


@router.post("/credentials/{credential_id}/renewal", response_model=Credential, summary="Renew a credential that expires within 30 days (10.4)")
async def renew_credential(
    credential_id: str,
    body: RenewalInput = RenewalInput(),
    caller: Session = Depends(manager),
    db: AsyncSession = Depends(get_db),
    registry: RegistryProvider = Depends(get_registry),
    tester: ConformanceTester = Depends(get_conformance_tester),
    wallets: Wallets = Depends(get_wallets),
) -> Credential:
    return await credentials.renew(db, caller, credential_id, body.register_consulted, registry, tester, wallets)


@router.post("/credentials/{credential_id}/revocation", response_model=Credential, summary="Revoke a credential (10.6)")
async def revoke_credential(
    credential_id: str, body: ReasonInput, caller: Session = Depends(manager), db: AsyncSession = Depends(get_db)
) -> Credential:
    return await credentials.revoke(db, caller, credential_id, body.reason)


@router.post("/credentials/{credential_id}/suspension", response_model=Credential, summary="Suspend a credential (10.6)")
async def suspend_credential(
    credential_id: str, body: SuspensionInput, caller: Session = Depends(manager), db: AsyncSession = Depends(get_db)
) -> Credential:
    return await credentials.suspend(db, caller, credential_id, body.reason, body.emergency)


@router.post("/credentials/{credential_id}/reinstatement", response_model=Credential, summary="Reinstate a suspended credential (10.6)")
async def reinstate_credential(
    credential_id: str, body: ReinstatementInput, caller: Session = Depends(manager), db: AsyncSession = Depends(get_db)
) -> Credential:
    return await credentials.reinstate(db, caller, credential_id, body.reason)


# ── Status lists ──────────────────────────────────────────────────


@router.get(
    "/status-lists",
    response_model=list[StatusList],
    summary="The issuers' status lists (10.6)",
    dependencies=[Depends(require_role("issuer", "governingAuthority"))],
)
async def list_status_lists(db: AsyncSession = Depends(get_db)) -> list[StatusList]:
    return await status_lists.list_all(db)


@router.get("/status-lists/{list_id}", response_class=Response, summary="A signed status list, as verifiers download it")
async def get_status_list(list_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    published = await status_lists.published(db, list_id)
    # VC-JOSE-COSE forbids the claim `vc`, from which EDC 0.17 reads the list. A connector does not
    # ask for the standard form by name, so whoever does gets that one.
    headers = {"Vary": "Accept", "Cache-Control": "no-cache"}
    if VC_JWT in request.headers.get("accept", ""):
        return Response(published.jwt, media_type=VC_JWT, headers=headers)
    return Response(published.legacy_jwt, media_type="application/jwt", headers=headers)


# ── Trusted issuer list ───────────────────────────────────────────


@router.get("/trusted-issuers/credential", response_class=Response, summary="The published list as a signed credential, as connectors load it (9.3)")
async def get_trusted_issuer_credential(db: AsyncSession = Depends(get_db)) -> Response:
    return Response(await trust_list.published_credential(db), media_type=VC_JWT, headers={"Cache-Control": "no-cache"})


@router.get(
    "/trusted-issuers/draft",
    response_model=TrustedIssuerDraft,
    summary="The list as it would be published now (9.3)",
    dependencies=[Depends(require_role("governingAuthority"))],
)
async def get_trusted_issuer_draft(db: AsyncSession = Depends(get_db)) -> TrustedIssuerDraft:
    return await trust_list.draft(db)


@router.post("/trusted-issuers/external", response_model=TrustedIssuerDraft, summary="Recognise an issuer of attribute credentials (9.2, 10.1)")
async def add_external_issuer(
    body: NewExternalIssuer, caller: Session = Depends(require_function("steering")), db: AsyncSession = Depends(get_db)
) -> TrustedIssuerDraft:
    return await trust_list.add_external(db, caller, body)


@router.delete(
    "/trusted-issuers/external/{entry_id}",
    response_model=TrustedIssuerDraft,
    summary="End the recognition of an external issuer",
)
async def remove_external_issuer(
    entry_id: str, caller: Session = Depends(require_function("steering")), db: AsyncSession = Depends(get_db)
) -> TrustedIssuerDraft:
    return await trust_list.remove_external(db, caller, entry_id)


@router.post("/trusted-issuers/publication", response_model=TrustedIssuerList, summary="Sign and publish the draft (9.3)")
async def publish_trusted_issuer_list(
    caller: Session = Depends(require_function("steering")), db: AsyncSession = Depends(get_db)
) -> TrustedIssuerList:
    return await trust_list.publish(db, caller)
