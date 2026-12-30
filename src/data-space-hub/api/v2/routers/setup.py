from api.core.database import get_db
from api.v2.did import DidResolver, get_did_resolver
from api.v2.schemas import Application, DidChallenge, DidProofInput, Session, SetupInput
from api.v2.services import setup
from api.v2.services.conformance import ConformanceTester, get_conformance_tester
from api.v2.services.hosting import Hosting, get_hosting
from api.v2.services.providers import Mailer, get_mailer
from api.v2.session import current_session
from api.v2.wallets import Wallets, get_wallets
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/applications/{application_id}", tags=["Onboarding"])


@router.put("/setup", response_model=Application, summary="Register the own DID and connector, or choose hosting (3.3 step 4, 9.5)")
async def save_setup(
    application_id: str,
    body: SetupInput,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
    hosting: Hosting = Depends(get_hosting),
    mailer: Mailer = Depends(get_mailer),
    wallets: Wallets = Depends(get_wallets),
) -> Application:
    return await setup.save_setup(db, caller, application_id, body, hosting, mailer, wallets)


@router.post("/did-challenge", response_model=DidChallenge, summary="A challenge to sign with a key of the DID document")
async def create_did_challenge(
    application_id: str, caller: Session = Depends(current_session), db: AsyncSession = Depends(get_db)
) -> DidChallenge:
    return await setup.create_challenge(db, caller, application_id)


@router.post("/did-proof", response_model=Application, summary="Prove control of the DID; the MembershipCredential follows (10.4)")
async def submit_did_proof(
    application_id: str,
    body: DidProofInput,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
    resolver: DidResolver = Depends(get_did_resolver),
    wallets: Wallets = Depends(get_wallets),
) -> Application:
    return await setup.submit_proof(db, caller, application_id, body.jws, resolver, wallets)


@router.post("/conformance-tests", response_model=Application, summary="Run the onboarding conformance test (3.3 step 6, 4.1)")
async def run_conformance_test(
    application_id: str,
    caller: Session = Depends(current_session),
    db: AsyncSession = Depends(get_db),
    tester: ConformanceTester = Depends(get_conformance_tester),
) -> Application:
    return await setup.run_conformance_test(db, caller, application_id, tester)
