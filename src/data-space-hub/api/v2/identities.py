"""The two identities the hub signs with: the issuer service and the governing authority.

They differ because an issuer never issues its own MembershipCredential (core 1.2) and because the
trusted issuer list is signed by the governing authority (9.3). Each has its own Vault transit key.
"""
from dataclasses import dataclass
from typing import Optional

from api.core.settings import KeyVaultSettings, ProjectSettings, PtfSettings
from api.services.clients import vault_service
from api.v2.credentials.vc_jwt import Signer, VaultTransitSigner
from api.v2.profile import profile, reference_prefix

GOVERNING_AUTHORITY_ID = "governing-authority"
ISSUER_SERVICE = "IssuerService"


@dataclass(frozen=True)
class Identity:
    did: str
    key_name: str

    @property
    def signer(self) -> Signer:
        return VaultTransitSigner(self.did, self.key_name)


def public_url(path: str) -> str:
    """An address of API v2 as the participants' connectors and wallets reach it."""
    return f"{ProjectSettings.app_url.rstrip('/')}/api/v2{path}"


def issuer_service() -> Identity:
    return Identity(ProjectSettings.issuer_did, KeyVaultSettings.key_name)


def _default_governing_did() -> str:
    return f"{ProjectSettings.issuer_did}:governance"


def governing_authority() -> Identity:
    return Identity(
        PtfSettings.governing_authority_did or _default_governing_did(),
        PtfSettings.governing_authority_key_name or f"{KeyVaultSettings.key_name}-governance",
    )


def governing_authority_name() -> str:
    return PtfSettings.governing_authority_name or f"{reference_prefix(profile())} governing authority"


def identity_of(did: str) -> Optional[Identity]:
    return next((i for i in (issuer_service(), governing_authority()) if i.did == did), None)


def ensure_keys() -> None:
    """Creates the governing authority's key unless it exists. api.main creates the issuer's."""
    vault_service.create_signing_key(governing_authority().key_name, auto_rotate_days=KeyVaultSettings.vault_key_auto_rotate_days)


def issuer_services() -> list[dict]:
    """The service entry through which a wallet requests its credentials (DCP)."""
    return [{"id": f"{ProjectSettings.issuer_did}#issuer-service", "type": ISSUER_SERVICE, "serviceEndpoint": public_url("/dcp")}]


def governing_did_document() -> Optional[dict]:
    """None when the governing authority hosts its DID document itself."""
    authority = governing_authority()
    if authority.did != _default_governing_did():
        return None
    return vault_service.prepare_did_document(authority.did, authority.key_name)
