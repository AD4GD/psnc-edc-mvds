from __future__ import annotations

from api.core.logging_config import setup_logging
from api.models.dto.responses import DIDResponse
from api.services.clients.vault_service import vault_service
from api.v2.identities import governing_did_document, issuer_services
from fastapi import APIRouter, HTTPException, status

logger = setup_logging()
router = APIRouter(tags=["Public key"])


@router.get(
    "/.well-known/did.json",
    response_model=DIDResponse,
    status_code=status.HTTP_200_OK,
    summary="Download issuer public key",
)
def did_document():
    """
    Retreive DID Document with public key for verifying signatures of issued Verifiable Credentials.
    """
    return vault_service.prepare_did_document(services=issuer_services())


@router.get("/governance/did.json", response_model=DIDResponse, summary="DID document of the governing authority (PTF 9.3)")
def governing_authority_did_document():
    document = governing_did_document()
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="The governing authority publishes its DID document itself.")
    return document
